"""APScheduler job for processing wave-based WhatsApp marketing campaigns."""

import logging
from datetime import datetime, timedelta, timezone

# pyrefly: ignore [missing-import]
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from database import CampaignContact, AdminLog, SessionLocal
from whatsapp import send_template

logger = logging.getLogger(__name__)

async def process_campaign_waves() -> None:
    """Check for pending campaign waves and send them."""
    logger.info("Scheduler: Checking for pending campaign waves...")
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        
        # Find contacts that are active and whose next wave is due
        pending_contacts = db.query(CampaignContact).filter(
            CampaignContact.status == "active",
            CampaignContact.next_schedule_at <= now
        ).all()
        
        if not pending_contacts:
            return

        success_count = 0
        wave2_count = 0
        wave3_count = 0

        for contact in pending_contacts:
            try:
                # We use the same template for simplicity, but this can be modified
                await send_template(contact.phone, contact.template_name)
                success_count += 1
                
                if contact.current_wave == 1:
                    # Upgrade to wave 2
                    contact.current_wave = 2
                    contact.last_sent_at = now
                    contact.next_schedule_at = now + timedelta(days=15)
                    wave2_count += 1
                elif contact.current_wave == 2:
                    # Upgrade to wave 3 and mark as completed
                    contact.current_wave = 3
                    contact.status = "completed"
                    contact.last_sent_at = now
                    contact.next_schedule_at = None
                    wave3_count += 1
                    
            except Exception as e:
                logger.error("Scheduler: Failed to send wave to %s: %s", contact.phone, e)
                contact.status = "failed"
                
        # Log the batch execution
        if success_count > 0:
            log = AdminLog(
                action="scheduler_processed_waves",
                details=f"Successfully sent {wave2_count} Wave-2 and {wave3_count} Wave-3 messages out of {len(pending_contacts)} due."
            )
            db.add(log)
            
        db.commit()
    except Exception as e:
        logger.error("Scheduler: Error processing campaigns: %s", e)
    finally:
        db.close()


# Singleton scheduler
scheduler = AsyncIOScheduler()

def start_scheduler():
    """Configure and start the APScheduler."""
    # Run the campaign processor every hour
    scheduler.add_job(
        process_campaign_waves, 
        'interval', 
        hours=1, 
        id='campaign_wave_job',
        replace_existing=True
    )
    scheduler.start()
    logger.info("Scheduler started. Campaign wave job registered.")

def stop_scheduler():
    """Shut down the scheduler."""
    scheduler.shutdown()
    logger.info("Scheduler stopped.")

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from django.utils import timezone
import logging

from .models import UserPreference, UserLoginLog
from membership.models import MembershipCard, MembershipLevel

User = get_user_model()
logger = logging.getLogger(__name__)


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserPreference.objects.create(user=instance)
        logger.info(f"用户偏好设置已创建: {instance.username}")
        
        try:
            regular_level = MembershipLevel.objects.filter(level_type='regular').first()
            if regular_level:
                MembershipCard.objects.create(
                    user=instance,
                    level=regular_level,
                    status='active'
                )
                logger.info(f"用户会员卡已创建: {instance.username}")
        except Exception as e:
            logger.error(f"创建用户会员卡失败: {str(e)}")


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    if hasattr(instance, 'preferences'):
        instance.preferences.save()

from platforms.kktix import KKTIXPlatform
from platforms.kham import KhamPlatform
from platforms.tixcraft import TixcraftPlatform
from platforms.ticketplus import TicketPlusPlatform
from models.schemas import PlatformType

PLATFORM_MAP = {
    PlatformType.KKTIX: KKTIXPlatform,
    PlatformType.KHAM: KhamPlatform,
    PlatformType.TIXCRAFT: TixcraftPlatform,
    PlatformType.TICKETPLUS: TicketPlusPlatform,
}


def get_platform(platform_type: PlatformType):
    cls = PLATFORM_MAP.get(platform_type)
    if not cls:
        raise ValueError(f"Unsupported platform: {platform_type}")
    return cls()

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateHoroscopeStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)

    def deconstruct(self):
        return (f"{self.__class__.__module__}.{self.__class__.__name__}", [], {})

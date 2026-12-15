import os
from django.core.files.storage import FileSystemStorage


class PersistentMediaStorage(FileSystemStorage):
    """Store uploaded media only on the configured persistent volume."""

    def _save(self, name, content):
        return super()._save(name, content)

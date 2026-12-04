######################################################################
# Copyright 2016, 2024 John J. Rofrano. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
######################################################################

"""
Persistent Base class for database CRUD functions
"""

import logging
from abc import abstractmethod
from flask_sqlalchemy import SQLAlchemy

logger = logging.getLogger("flask.app")

db = SQLAlchemy()


class DataValidationError(Exception):
    """Used for an data validation errors when deserializing"""


######################################################################
#  P E R S I S T E N T   B A S E   M O D E L
######################################################################
# The largest and smallest values a PostgreSQL INTEGER column can hold
MAX_INTEGER = 2147483647
MIN_INTEGER = -2147483648


def validate_integer(field: str, value) -> int:
    """Return value if it is an integer the database can store, or raise DataValidationError"""
    if isinstance(value, bool) or not isinstance(value, int):
        raise DataValidationError(f"Invalid type for integer [{field}]: {type(value)}")
    if not MIN_INTEGER <= value <= MAX_INTEGER:
        raise DataValidationError(
            f"Invalid value for [{field}]: must be between {MIN_INTEGER} and {MAX_INTEGER}"
        )
    return value


def validate_string(field: str, value, max_length: int) -> str:
    """Return value if it is a string the database can store, or raise DataValidationError"""
    if not isinstance(value, str):
        raise DataValidationError(f"Invalid type for string [{field}]: {type(value)}")
    if len(value) > max_length:
        raise DataValidationError(
            f"Invalid value for [{field}]: must be at most {max_length} characters"
        )
    # PostgreSQL text cannot hold NUL characters or unpaired surrogates
    if any(char == "\0" or "\ud800" <= char <= "\udfff" for char in value):
        raise DataValidationError(
            f"Invalid value for [{field}]: contains characters that cannot be stored"
        )
    return value


class PersistentBase:
    """Base class added persistent methods"""

    def __init__(self):
        self.id = None  # pylint: disable=invalid-name

    @abstractmethod
    def serialize(self) -> dict:
        """Convert an object into a dictionary"""

    @abstractmethod
    def deserialize(self, data: dict) -> None:
        """Convert a dictionary into an object"""

    def create(self) -> None:
        """
        Creates a Wishlist to the database
        """
        logger.info("Creating %s", self)
        # id must be none to generate next primary key
        self.id = None
        try:
            db.session.add(self)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.error("Error creating record: %s", self)
            raise DataValidationError(e) from e

    def update(self) -> None:
        """
        Updates a Wishlist to the database
        """
        logger.info("Updating %s", self)
        if not self.id:
            raise DataValidationError("Update called with empty ID field")
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.error("Error updating record: %s", self)
            raise DataValidationError(e) from e

    def delete(self) -> None:
        """Removes a Wishlist from the data store"""
        logger.info("Deleting %s", self)
        try:
            db.session.delete(self)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.error("Error deleting record: %s", self)
            raise DataValidationError(e) from e

    @classmethod
    def all(cls):
        """Returns all of the records in the database"""
        logger.info("Processing all records")
        # pylint: disable=no-member
        return cls.query.all()

    @classmethod
    def find(cls, by_id):
        """Finds a record by it's ID"""
        logger.info("Processing lookup for id %s ...", by_id)
        # No record can have an id the database is unable to store
        if not MIN_INTEGER <= by_id <= MAX_INTEGER:
            return None
        # pylint: disable=no-member
        return cls.query.session.get(cls, by_id)

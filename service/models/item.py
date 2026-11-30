"""
Item Model
"""

from .persistent_base import (
    db,
    PersistentBase,
    DataValidationError,
    validate_integer,
    validate_string,
)


class Item(db.Model, PersistentBase):
    """
    Class that represents an Item
    """

    # Table Schema
    id = db.Column(db.Integer, primary_key=True)
    wishlist_id = db.Column(
        db.Integer, db.ForeignKey("wish_list.id", ondelete="CASCADE"), nullable=False
    )
    product_id = db.Column(db.Integer, nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    note = db.Column(db.String(256), nullable=True)  # optional note field

    @classmethod
    def find_by_product_id(cls, wishlist_id: int, product_id: int):
        """Returns the Items for the given product in one WishList, ordered by id"""
        return (
            cls.query.filter(cls.wishlist_id == wishlist_id, cls.product_id == product_id)
            .order_by(cls.id)
            .all()
        )

    def serialize(self) -> dict:
        """Convert an Item into a dictionary"""
        return {
            "id": self.id,
            "wishlist_id": self.wishlist_id,
            "product_id": self.product_id,
            "quantity": self.quantity,
            "note": self.note,
        }

    def deserialize(self, data: dict, default_quantity: int | None = None) -> "Item":
        """
        Convert a dictionary into an Item

        Args:
            data: the item fields; wishlist_id is optional because the
                route usually supplies it from the URL
            default_quantity: quantity to use when none is given
                (None means quantity is required)
        """
        if not isinstance(data, dict):
            raise DataValidationError("Invalid Item: request body must be a JSON object")
        try:
            product_id = validate_integer("product_id", data["product_id"])
            if "quantity" not in data and default_quantity is not None:
                quantity = default_quantity
            else:
                quantity = data["quantity"]
            validate_integer("quantity", quantity)
            if quantity < 1:
                raise DataValidationError(
                    "Invalid value for [quantity]: must be at least 1"
                )
            note = data.get("note")  # optional field
            if note is not None:
                validate_string("note", note, 256)
            self.wishlist_id = data.get("wishlist_id", self.wishlist_id)
            self.product_id = product_id
            self.quantity = quantity
            self.note = note
        except KeyError as error:
            raise DataValidationError(
                "Invalid Item: missing " + error.args[0]
            ) from error
        return self

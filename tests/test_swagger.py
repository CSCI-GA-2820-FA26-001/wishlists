"""
Swagger Documentation Test Suite

Checks that /api/swagger.json documents every endpoint with a description,
its response codes, and the payload models.
"""

import logging
from unittest import TestCase
from wsgi import app
from service.common import status

SPEC_URL = "/api/swagger.json"

# Every documented operation and the response codes it must list
EXPECTED_RESPONSES = {
    ("get", "/wishlists"): {"200", "400"},
    ("post", "/wishlists"): {"201", "400", "409", "415"},
    ("get", "/wishlists/{wishlist_id}"): {"200", "404"},
    ("put", "/wishlists/{wishlist_id}"): {"200", "400", "404", "409", "415"},
    ("delete", "/wishlists/{wishlist_id}"): {"204"},
    ("put", "/wishlists/{wishlist_id}/clear"): {"200", "404"},
    ("get", "/wishlists/{wishlist_id}/items"): {"200", "400", "404"},
    ("post", "/wishlists/{wishlist_id}/items"): {"201", "400", "404", "415"},
    ("get", "/wishlists/{wishlist_id}/items/{item_id}"): {"200", "404"},
    ("put", "/wishlists/{wishlist_id}/items/{item_id}"): {"200", "400", "404", "415"},
    ("delete", "/wishlists/{wishlist_id}/items/{item_id}"): {"204"},
}

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


######################################################################
#  T E S T   C A S E S
######################################################################
class TestSwaggerDocs(TestCase):
    """Swagger Documentation Tests"""

    @classmethod
    def setUpClass(cls):
        """Load the Swagger spec once"""
        app.config["TESTING"] = True
        app.logger.setLevel(logging.CRITICAL)
        response = app.test_client().get(SPEC_URL)
        assert response.status_code == status.HTTP_200_OK
        cls.spec = response.get_json()

    def operations(self):
        """Yield (method, path, operation) for every documented operation"""
        for path, item in self.spec["paths"].items():
            for method, operation in item.items():
                if method in HTTP_METHODS:
                    yield method, path, operation

    def test_spec_describes_the_api(self):
        """It should serve the spec under the /api prefix with a title and version"""
        self.assertEqual(self.spec["basePath"], "/api")
        self.assertEqual(self.spec["info"]["title"], "Wishlist REST API Service")
        self.assertTrue(self.spec["info"]["version"])

    def test_every_endpoint_is_documented(self):
        """It should document exactly the wishlist, item and clear operations"""
        documented = {(method, path) for method, path, _ in self.operations()}
        self.assertEqual(documented, set(EXPECTED_RESPONSES))

    def test_every_endpoint_has_a_description(self):
        """It should give every operation a summary and an operationId"""
        for method, path, operation in self.operations():
            with self.subTest(operation=f"{method.upper()} {path}"):
                self.assertTrue(operation.get("summary"))
                self.assertTrue(operation.get("operationId"))

    def test_every_endpoint_lists_its_response_codes(self):
        """It should list the success and error codes of every operation"""
        for method, path, operation in self.operations():
            with self.subTest(operation=f"{method.upper()} {path}"):
                responses = operation["responses"]
                self.assertEqual(set(responses), EXPECTED_RESPONSES[(method, path)])
                for code, response in responses.items():
                    self.assertTrue(response.get("description"), f"{code} has no description")

    def test_error_responses_use_the_error_model(self):
        """It should document the JSON body of every 4xx response"""
        for method, path, operation in self.operations():
            for code, response in operation["responses"].items():
                if code.startswith("4"):
                    with self.subTest(operation=f"{method.upper()} {path}", code=code):
                        self.assertEqual(response["schema"]["$ref"], "#/definitions/Error")

    def test_payload_models(self):
        """It should define the Wishlist, Item and Error models with their fields"""
        definitions = self.spec["definitions"]
        expected_fields = {
            "WishlistCreate": {"name", "customer_id", "note"},
            "WishlistModel": {"name", "customer_id", "note", "id", "items"},
            "ItemCreate": {"product_id", "quantity", "note"},
            "ItemUpdate": {"product_id", "quantity", "note"},
            "ItemModel": {"product_id", "quantity", "note", "id", "wishlist_id"},
            "Error": {"status", "error", "message"},
        }
        for name, fields in expected_fields.items():
            with self.subTest(model=name):
                self.assertIn(name, definitions)
                properties = self.model_properties(name)
                self.assertTrue(fields.issubset(properties), f"{name} is missing {fields - set(properties)}")

    def model_properties(self, name):
        """Return the properties of a model, including those it inherits"""
        definition = self.spec["definitions"][name]
        properties = dict(definition.get("properties", {}))
        for part in definition.get("allOf", []):
            if "$ref" in part:
                properties.update(self.model_properties(part["$ref"].split("/")[-1]))
            properties.update(part.get("properties", {}))
        return properties

    def test_required_fields_and_constraints(self):
        """It should mark the required fields and document their limits"""
        definitions = self.spec["definitions"]
        wishlist = definitions["WishlistCreate"]
        item = definitions["ItemCreate"]
        item_update = definitions["ItemUpdate"]
        self.assertEqual(set(wishlist["required"]), {"name", "customer_id"})
        self.assertEqual(set(item["required"]), {"product_id"})
        self.assertEqual(set(item_update["required"]), {"product_id", "quantity"})
        self.assertEqual(wishlist["properties"]["name"]["maxLength"], 64)
        self.assertEqual(wishlist["properties"]["note"]["maxLength"], 256)
        for model in (item, item_update):
            self.assertEqual(model["properties"]["note"]["maxLength"], 256)
            self.assertEqual(model["properties"]["quantity"]["minimum"], 1)

    def test_request_bodies_use_the_right_model(self):
        """It should require quantity when updating an item but not when adding one"""
        expected = {
            ("post", "/wishlists"): "WishlistCreate",
            ("put", "/wishlists/{wishlist_id}"): "WishlistCreate",
            ("post", "/wishlists/{wishlist_id}/items"): "ItemCreate",
            ("put", "/wishlists/{wishlist_id}/items/{item_id}"): "ItemUpdate",
        }
        for (method, path), model in expected.items():
            with self.subTest(operation=f"{method.upper()} {path}"):
                parameters = self.spec["paths"][path][method]["parameters"]
                body = [p for p in parameters if p["in"] == "body"]
                self.assertEqual(len(body), 1)
                self.assertEqual(body[0]["schema"]["$ref"], f"#/definitions/{model}")

    def test_query_parameters(self):
        """It should document the customer_id and product_id query filters"""
        list_wishlists = self.spec["paths"]["/wishlists"]["get"]
        list_items = self.spec["paths"]["/wishlists/{wishlist_id}/items"]["get"]
        wishlist_params = {p["name"]: p for p in list_wishlists["parameters"]}
        item_params = {p["name"]: p for p in list_items["parameters"]}
        self.assertEqual(wishlist_params["customer_id"]["in"], "query")
        self.assertEqual(wishlist_params["customer_id"]["type"], "integer")
        self.assertEqual(item_params["product_id"]["in"], "query")
        self.assertEqual(item_params["product_id"]["type"], "integer")

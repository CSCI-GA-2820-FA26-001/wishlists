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
Bad Data Test Suite

Every error must be a JSON 4xx response, never a 500 or an HTML page
"""

# pylint: disable=duplicate-code
import os
import logging
from unittest import TestCase
from wsgi import app
from service.common import status
from service.models import db, Item, WishList
from tests.factories import WishListFactory, ItemFactory

DATABASE_URI = os.getenv(
    "DATABASE_URI", "postgresql+psycopg://postgres:postgres@localhost:5432/testdb"
)
BASE_URL = "/api/wishlists"


class TestBadData(TestCase):
    """Bad Data Tests"""

    @classmethod
    def setUpClass(cls):
        """Run once before all tests"""
        app.config["TESTING"] = True
        app.config["DEBUG"] = False
        app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URI
        app.logger.setLevel(logging.CRITICAL)
        cls.app_context = app.app_context()
        cls.app_context.push()

    @classmethod
    def tearDownClass(cls):
        """Run once after all tests"""
        db.session.remove()
        cls.app_context.pop()

    def setUp(self):
        """Runs before each test"""
        self.client = app.test_client()
        db.session.query(Item).delete()
        db.session.query(WishList).delete()
        db.session.commit()

    def tearDown(self):
        """This runs after each test"""
        db.session.remove()

    def _wishlist(self):
        """Create a Wishlist in the database"""
        wishlist = WishListFactory()
        wishlist.create()
        return wishlist

    def _assert_json_error(self, response, *codes):
        """Check that a response is a JSON error with one of the expected status codes"""
        self.assertIn(response.status_code, codes)
        self.assertEqual(response.content_type, "application/json")
        data = response.get_json()
        self.assertEqual(data["status"], response.status_code)
        self.assertTrue(data["error"])
        self.assertTrue(data["message"])

    def _body_endpoints(self):
        """Return (method, url, valid payload) for every endpoint that reads a JSON body"""
        wishlist = self._wishlist()
        item = ItemFactory(wishlist=wishlist, wishlist_id=wishlist.id)
        item.create()
        url = f"{BASE_URL}/{wishlist.id}"
        wishlist_data = {"name": "Bad data", "customer_id": wishlist.customer_id}
        item_data = {"product_id": 1, "quantity": 1}
        return [
            ("POST", BASE_URL, wishlist_data),
            ("PUT", url, wishlist_data),
            ("POST", f"{url}/items", item_data),
            ("PUT", f"{url}/items/{item.id}", item_data),
        ]

    def test_bad_bodies_return_json_errors(self):
        """It should return a JSON 400 for a body that is not a JSON object"""
        bodies = ["", "{", "null", "[]", '"text"', "5", "{}", b"\xff\xfe", "[" * 100000]
        for method, url, _ in self._body_endpoints():
            for body in bodies:
                with self.subTest(method=method, url=url, body=body[:10]):
                    response = self.client.open(
                        url, method=method, data=body, content_type="application/json"
                    )
                    self._assert_json_error(response, status.HTTP_400_BAD_REQUEST)

    def test_wrong_content_type_returns_json_error(self):
        """It should return a JSON 415 when the Content-Type is wrong or missing"""
        for method, url, _ in self._body_endpoints():
            for content_type in (None, "text/plain", "application/x-www-form-urlencoded"):
                with self.subTest(method=method, url=url, content_type=content_type):
                    response = self.client.open(
                        url, method=method, data="{}", content_type=content_type
                    )
                    self._assert_json_error(
                        response, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
                    )

    def test_missing_fields_return_json_errors(self):
        """It should return a JSON 400 when a required field is missing"""
        for method, url, payload in self._body_endpoints():
            for field in payload:
                if method == "POST" and field == "quantity":
                    continue  # quantity defaults to 1 when adding an item
                with self.subTest(method=method, url=url, field=field):
                    body = {key: value for key, value in payload.items() if key != field}
                    response = self.client.open(url, method=method, json=body)
                    self._assert_json_error(response, status.HTTP_400_BAD_REQUEST)

    def test_bad_values_return_json_errors(self):
        """It should return a JSON 400 for wrong types and values the database can't store"""
        wrong_types = [[], {}, True, 1.5]
        bad_integers = wrong_types + [None, "1", 2147483648, -2147483649, 10**20]
        bad_strings = wrong_types + [123, "\0", "a\0b", "\ud800", "x" * 257]
        for method, url, payload in self._body_endpoints():
            for field in list(payload) + ["note"]:
                is_string = field in ("name", "note")
                for value in bad_strings if is_string else bad_integers:
                    with self.subTest(method=method, url=url, field=field, value=value):
                        response = self.client.open(
                            url, method=method, json={**payload, field: value}
                        )
                        self._assert_json_error(response, status.HTTP_400_BAD_REQUEST)

    def test_error_messages_do_not_show_sql(self):
        """It should not expose SQL in the message when a value is too long"""
        response = self.client.post(
            BASE_URL, json={"name": "x" * 65, "customer_id": 1001}
        )
        self._assert_json_error(response, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn("INSERT", response.get_json()["message"])

    def test_ids_too_large_for_the_database(self):
        """It should treat ids too large for the database as not found"""
        for big in (2147483648, 10**20):
            wishlist_url = f"{BASE_URL}/{big}"
            item_url = f"{BASE_URL}/{self._wishlist().id}/items/{big}"
            requests = [
                ("GET", wishlist_url, None),
                ("PUT", wishlist_url, {"name": "Big", "customer_id": 1001}),
                ("PUT", f"{wishlist_url}/clear", None),
                ("GET", f"{wishlist_url}/items", None),
                ("POST", f"{wishlist_url}/items", {"product_id": 1}),
                ("GET", item_url, None),
                ("PUT", item_url, {"product_id": 1, "quantity": 1}),
            ]
            for method, url, body in requests:
                with self.subTest(method=method, url=url):
                    response = self.client.open(url, method=method, json=body)
                    self._assert_json_error(response, status.HTTP_404_NOT_FOUND)
            for url in (wishlist_url, item_url, f"{wishlist_url}/items/1"):
                with self.subTest(method="DELETE", url=url):
                    response = self.client.delete(url)
                    self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_unknown_urls_and_ids_return_json_errors(self):
        """It should return a JSON 404 for unknown or badly formed ids and URLs"""
        for path in ("/0", "/abc", "/-1", "/1.5", "/%00", "/%ff", "/1/nope"):
            with self.subTest(path=path):
                self._assert_json_error(
                    self.client.get(BASE_URL + path), status.HTTP_404_NOT_FOUND
                )

    def test_bad_filters_return_json_errors(self):
        """It should return a JSON 400 for filters that are not valid integers"""
        wishlist = self._wishlist()
        for value in ("", "abc", "1.5", "%00", "2147483648", "9" * 30):
            for url in (
                f"{BASE_URL}?customer_id={value}",
                f"{BASE_URL}/{wishlist.id}/items?product_id={value}",
            ):
                with self.subTest(url=url):
                    self._assert_json_error(
                        self.client.get(url), status.HTTP_400_BAD_REQUEST
                    )

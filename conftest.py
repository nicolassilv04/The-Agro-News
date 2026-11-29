import os


os.environ["TAN_ENV"] = "test"
os.environ.pop("TAN_TEST_MODE", None)

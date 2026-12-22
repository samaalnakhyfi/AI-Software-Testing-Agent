"""Minimal stand-ins for Playwright objects so the agent logic can be tested offline."""


class FakeLocator:
    def __init__(self, count, text="", page=None):
        self._count = count
        self._text = text
        self.page = page

    @property
    def first(self):
        return self

    def count(self):
        return self._count

    def click(self):
        if self._count == 0:
            raise RuntimeError("No element to click")

    def fill(self, value):
        if self._count == 0:
            raise RuntimeError("No element to fill")


class FakePage:
    def __init__(self, title="Example Domain", url="https://example.com/", links=("Learn more",), text=("Example Domain",)):
        self._title = title
        self.url = url
        self.links = list(links)
        self.text = list(text)

    def title(self):
        return self._title

    def locator(self, selector):
        if selector == "a":
            return FakeLocator(len(self.links))
        return FakeLocator(1)

    def get_by_role(self, role, name):
        return FakeLocator(sum(name.lower() in link.lower() for link in self.links))

    def get_by_text(self, text):
        return FakeLocator(sum(text.lower() in item.lower() for item in self.text))


class FakeResponse:
    def __init__(self, status=200):
        self.status = status
        self.ok = 200 <= status < 400

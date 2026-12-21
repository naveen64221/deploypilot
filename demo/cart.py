"""A tiny shopping cart, used to demo DeployPilot.

To see DeployPilot in action, break this on a branch (for example change
`1 - self.discount` to `1 + self.discount`), open a pull request, and let CI fail.
"""


class Cart:
    def __init__(self) -> None:
        self.items: list[tuple[str, float, int]] = []
        self.discount = 0.0

    def add(self, name: str, price: float, quantity: int = 1) -> None:
        self.items.append((name, price, quantity))

    def apply_discount(self, rate: float) -> None:
        if not 0 <= rate < 1:
            raise ValueError("discount must be between 0 and 1")
        self.discount = rate

    def total(self) -> float:
        subtotal = sum(price * quantity for _, price, quantity in self.items)
        return round(subtotal * (1 - self.discount), 2)

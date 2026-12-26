"""Small price-time priority limit-order book, with integer ticks and lots."""
from dataclasses import dataclass
from enum import Enum


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


@dataclass
class Order:
    id: str
    owner: str
    side: Side
    price: int | None
    qty: int


@dataclass(frozen=True)
class Fill:
    maker_id: str
    taker_id: str
    maker: str
    taker: str
    taker_side: Side
    price: int
    qty: int


class OrderBook:
    """Market orders are IOC; unfilled limit orders rest. Fill at maker price.

    This educational implementation uses lists, not an optimized exchange data
    structure. Unique order IDs are required throughout a book's lifetime.
    """
    def __init__(self):
        self._bids: list[Order] = []
        self._asks: list[Order] = []
        self._seen: set[str] = set()

    def _orders(self, side: Side) -> list[Order]:
        return self._bids if side == Side.BUY else self._asks

    def best(self, side: Side) -> int | None:
        orders = self._orders(side)
        return orders[0].price if orders else None

    def depth(self, side: Side, price: int) -> int:
        return sum(o.qty for o in self._orders(side) if o.price == price)

    def remaining(self, order_id: str) -> int:
        return next((o.qty for o in self._bids + self._asks if o.id == order_id), 0)

    def cancel(self, order_id: str) -> int:
        """Return cancelled lots; unknown or completely filled orders return 0."""
        for orders in (self._bids, self._asks):
            for i, order in enumerate(orders):
                if order.id == order_id:
                    return orders.pop(i).qty
        return 0

    def submit(self, order: Order) -> list[Fill]:
        if not isinstance(order.side, Side):
            raise ValueError("side must be a Side")
        if type(order.qty) is not int or order.qty <= 0:
            raise ValueError("quantity must be a positive integer")
        if order.price is not None and (type(order.price) is not int or order.price <= 0):
            raise ValueError("limit price must be a positive integer tick")
        if not order.id or not order.owner or order.id in self._seen:
            raise ValueError("order ID must be unique; owner must be nonempty")
        opposite = self._orders(Side.SELL if order.side == Side.BUY else Side.BUY)
        # Reject self-crossing before altering book state. Owner's resting
        # executable liquidity is not silently cancelled or matched.
        for maker in opposite:
            crosses = order.price is None or (
                maker.price <= order.price if order.side == Side.BUY else maker.price >= order.price
            )
            if not crosses:
                break
            if maker.owner == order.owner:
                raise ValueError("self-crossing order")
        self._seen.add(order.id)
        qty = order.qty
        fills = []
        while qty and opposite:
            maker = opposite[0]
            if order.price is not None and (
                (order.side == Side.BUY and maker.price > order.price)
                or (order.side == Side.SELL and maker.price < order.price)
            ):
                break
            size = min(qty, maker.qty)
            fills.append(Fill(maker.id, order.id, maker.owner, order.owner,
                              order.side, maker.price, size))
            qty -= size
            maker.qty -= size
            if maker.qty == 0:
                opposite.pop(0)
        if qty and order.price is not None:
            orders = self._orders(order.side)
            orders.append(Order(order.id, order.owner, order.side, order.price, qty))
            # Stable sort preserves FIFO at equal prices.
            orders.sort(key=lambda o: o.price, reverse=order.side == Side.BUY)
        return fills

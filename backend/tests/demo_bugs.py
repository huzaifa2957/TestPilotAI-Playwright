"""Planted bugs of the demo target API and the generated cases that detect them (DEMO).

Shared by ATC-28 (executor) and ATC-36 (IT-1). BUG-06 is an authorization fault and is not
detectable in this phase (it needs Module 5 security testing, out of scope).
"""

#: Planted bug -> (test case name, expected verdict reason).
BUG_CASES: dict[str, tuple[str, str]] = {
    "BUG-01": ("POST /books [boundary] below_min_length:title", "server_error"),
    "BUG-02": ("GET /books/{bookId} [negative] unknown_resource:bookId", "accepted_invalid_input"),
    "BUG-03": ("POST /orders [positive] positive", "unexpected_status"),
    "BUG-04": ("GET /orders/{orderId} [positive] positive", "schema_violation"),
    "BUG-05": ("POST /orders [boundary] at_max:quantity", "server_error"),
}

"""Your turn, a warm-up: the function runs, but its answer is wrong."""


def tram_cost(typed: str) -> str:
    """Exercise 1 (fix). Return the cost of the tickets, such as `32 coins` for `4` tickets.

    `typed` is what a person typed: the number of tickets, as text. A ticket costs 8 coins.
    """
    coins = typed * 8
    return f"{coins} coins"


def main() -> None:
    print(tram_cost("4"))


if __name__ == "__main__":
    main()

from game.models import Phase
from game.state import GameState


def print_separator() -> None:
    print("\n" + "=" * 60 + "\n")


def run_terminal_game() -> None:
    game = GameState()

    last_message = "New game started."

    while True:
        print_separator()

        if last_message:
            print(last_message)
            print()

        if game.phase == Phase.ROUND:
            print(game.round_report())
            print()
            print("Commands:")
            print("  d = draw character")
            print("  b = bank/end round")
            print("  p = view character pool/odds")
            print("  q = quit")

            command = input("> ").strip().lower()

            if command == "d":
                last_message = game.draw_character()
            elif command == "b":
                last_message = game.bank_round()
            elif command == "p":
                last_message = game.pool_report()
            elif command == "q":
                break
            else:
                last_message = "Unknown command."

        elif game.phase == Phase.SHOP:
            print(game.shop_report())
            print()
            print("Commands:")
            print("  1-6 = buy shop option")
            print("  u = upgrade capacity")
            print("  c = continue to next round")
            print("  p = view character pool/odds")
            print("  q = quit")

            command = input("> ").strip().lower()

            if command.isdigit():
                shop_index = int(command) - 1
                last_message = game.buy_shop_character(shop_index)
            elif command == "u":
                last_message = game.upgrade_capacity()
            elif command == "c":
                last_message = game.continue_to_next_round()
            elif command == "p":
                last_message = game.pool_report()
            elif command == "q":
                break
            else:
                last_message = "Unknown command."

        elif game.phase == Phase.GAME_OVER:
            print(game.game_over_report())
            print()
            print("Commands:")
            print("  n = new game")
            print("  p = view final character pool")
            print("  q = quit")

            command = input("> ").strip().lower()

            if command == "n":
                game.start_new_game()
                last_message = "New game started."
            elif command == "p":
                last_message = game.pool_report()
            elif command == "q":
                break
            else:
                last_message = "Unknown command."


if __name__ == "__main__":
    run_terminal_game()
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pygame

from game.models import Phase
from game.state import GameState


SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
FPS = 60

BG = (24, 22, 30)
PANEL = (38, 35, 48)
PANEL_DARK = (28, 26, 36)
TEXT = (235, 230, 220)
MUTED_TEXT = (170, 165, 160)
BUTTON = (70, 62, 92)
BUTTON_HOVER = (95, 84, 125)
BUTTON_DISABLED = (60, 58, 65)
SAFE_CARD = (58, 72, 62)
NEGATIVE_CARD = (90, 48, 58)
BORDER = (140, 120, 180)


@dataclass
class Button:
    rect: pygame.Rect
    text: str
    action: Callable[[], None]
    enabled: bool = True

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        mouse_pos = pygame.mouse.get_pos()
        hovered = self.rect.collidepoint(mouse_pos)

        if not self.enabled:
            color = BUTTON_DISABLED
        elif hovered:
            color = BUTTON_HOVER
        else:
            color = BUTTON

        pygame.draw.rect(surface, color, self.rect, border_radius=8)
        pygame.draw.rect(surface, BORDER, self.rect, width=2, border_radius=8)

        draw_wrapped_text(
            surface=surface,
            text=self.text,
            font=font,
            color=TEXT if self.enabled else MUTED_TEXT,
            rect=self.rect.inflate(-12, -10),
            line_spacing=4,
            center=True,
        )

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.enabled:
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.action()
                return True

        return False


class PygameApp:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Mysti's Manor - Python Prototype")

        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.clock = pygame.time.Clock()

        self.font = pygame.font.SysFont("consolas", 20)
        self.small_font = pygame.font.SysFont("consolas", 16)
        self.title_font = pygame.font.SysFont("consolas", 34, bold=True)
        self.card_font = pygame.font.SysFont("consolas", 17)

        self.game = GameState()
        self.message = "New game started."

        self.show_pool_screen = False
        self.pool_scroll = 0
        self.selected_shop_index = 0

        self.buttons: list[Button] = []
        self.running = True

    def run(self) -> None:
        while self.running:
            self.handle_events()
            self.draw()
            pygame.display.flip()
            self.clock.tick(FPS)

        pygame.quit()

    def handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                return

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.show_pool_screen:
                        self.show_pool_screen = False
                    else:
                        self.running = False

            if self.show_pool_screen and event.type == pygame.MOUSEWHEEL:
                self.pool_scroll += event.y * 28
                self.pool_scroll = min(self.pool_scroll, 0)

            for button in list(self.buttons):
                if button.handle_event(event):
                    break

    def draw(self) -> None:
        self.buttons = []
        self.screen.fill(BG)

        if self.game.phase == Phase.ROUND:
            self.draw_round_screen()
        elif self.game.phase == Phase.SHOP:
            self.draw_shop_screen()
        elif self.game.phase == Phase.GAME_OVER:
            self.draw_game_over_screen()

        if self.show_pool_screen:
            self.draw_pool_overlay()

    # ---------- Screen actions ----------

    def draw_character(self) -> None:
        self.message = self.game.draw_character()

    def bank_round(self) -> None:
        self.message = self.game.bank_round()

    def open_pool_screen(self) -> None:
        self.show_pool_screen = True
        self.pool_scroll = 0

    def close_pool_screen(self) -> None:
        self.show_pool_screen = False

    def buy_shop_option(self, index: int) -> None:
        self.message = self.game.buy_shop_character(index)
        self.selected_shop_index = index

    def upgrade_capacity(self) -> None:
        self.message = self.game.upgrade_capacity()

    def continue_round(self) -> None:
        self.message = self.game.continue_to_next_round()

    def start_new_game(self) -> None:
        self.game.start_new_game()
        self.message = "New game started."
        self.show_pool_screen = False
        self.pool_scroll = 0
        self.selected_shop_index = 0

    # ---------- Main round screen ----------

    def draw_round_screen(self) -> None:
        draw_text(self.screen, "Mysti's Manor", self.title_font, TEXT, (32, 24))

        self.draw_top_stats()

        draw_panel(self.screen, pygame.Rect(30, 110, 830, 430))
        draw_text(self.screen, "Current Space", self.font, TEXT, (50, 130))

        self.draw_character_cards(pygame.Rect(50, 170, 790, 330))

        draw_panel(self.screen, pygame.Rect(890, 110, 360, 430))
        draw_text(self.screen, "Round Status", self.font, TEXT, (910, 130))

        status_text = (
            f"Round rewards:\n"
            f"{self.game.round_points} points\n"
            f"${self.game.round_money}\n\n"
            f"Space:\n"
            f"{len(self.game.characters_in_space)} / {self.game.capacity}\n\n"
            f"Negatives:\n"
            f"{self.game.negative_count} / {self.game.NEGATIVE_LIMIT}\n\n"
            f"Remaining draw pool:\n"
            f"{len(self.game.round_draw_pool)} copies"
        )

        draw_wrapped_text(
            self.screen,
            status_text,
            self.font,
            TEXT,
            pygame.Rect(910, 170, 320, 250),
        )

        self.draw_message_box()

        self.add_button(
            pygame.Rect(50, 610, 220, 60),
            "Draw Character",
            self.draw_character,
        )
        self.add_button(
            pygame.Rect(290, 610, 220, 60),
            "Bank Round",
            self.bank_round,
            enabled=len(self.game.characters_in_space) > 0,
        )
        self.add_button(
            pygame.Rect(530, 610, 260, 60),
            "View Character Pool / Odds",
            self.open_pool_screen,
        )

    def draw_character_cards(self, area: pygame.Rect) -> None:
        columns = 5
        card_gap = 14
        card_width = (area.width - card_gap * (columns - 1)) // columns
        card_height = 120

        for index in range(self.game.capacity):
            row = index // columns
            col = index % columns

            x = area.x + col * (card_width + card_gap)
            y = area.y + row * (card_height + card_gap)

            card_rect = pygame.Rect(x, y, card_width, card_height)

            if index < len(self.game.characters_in_space):
                character = self.game.characters_in_space[index]
                card_color = NEGATIVE_CARD if character.negative else SAFE_CARD
                pygame.draw.rect(self.screen, card_color, card_rect, border_radius=8)
                pygame.draw.rect(self.screen, BORDER, card_rect, width=2, border_radius=8)

                trait = "NEGATIVE" if character.negative else "SAFE"
                text = (
                    f"{character.name}\n"
                    f"+{character.points} pts\n"
                    f"+${character.money}\n"
                    f"{trait}"
                )
            else:
                pygame.draw.rect(self.screen, PANEL_DARK, card_rect, border_radius=8)
                pygame.draw.rect(self.screen, BORDER, card_rect, width=2, border_radius=8)
                text = "Empty Slot"

            draw_wrapped_text(
                self.screen,
                text,
                self.card_font,
                TEXT,
                card_rect.inflate(-12, -10),
                line_spacing=3,
                center=True,
            )

    # ---------- Shop screen ----------

    def draw_shop_screen(self) -> None:
        draw_text(self.screen, "Mysti's Manor - Shop", self.title_font, TEXT, (32, 24))
        self.draw_top_stats()

        draw_panel(self.screen, pygame.Rect(30, 110, 800, 470))
        draw_text(self.screen, "Shop Options", self.font, TEXT, (50, 130))

        self.draw_shop_grid(pygame.Rect(50, 170, 760, 380))

        draw_panel(self.screen, pygame.Rect(860, 110, 390, 470))
        draw_text(self.screen, "Character Details", self.font, TEXT, (880, 130))

        self.draw_shop_detail(pygame.Rect(880, 170, 350, 360))

        self.draw_message_box()

        self.add_button(
            pygame.Rect(50, 610, 250, 60),
            "Upgrade Space",
            self.upgrade_capacity,
            enabled=self.can_upgrade_capacity(),
        )
        self.add_button(
            pygame.Rect(320, 610, 280, 60),
            "View Character Pool / Odds",
            self.open_pool_screen,
        )
        self.add_button(
            pygame.Rect(620, 610, 250, 60),
            "Continue to Next Round",
            self.continue_round,
        )

    def draw_shop_grid(self, area: pygame.Rect) -> None:
        columns = 3
        gap = 14
        card_width = (area.width - gap * (columns - 1)) // columns
        card_height = 165

        mouse_pos = pygame.mouse.get_pos()

        for index, character in enumerate(self.game.shop_options):
            row = index // columns
            col = index % columns

            x = area.x + col * (card_width + gap)
            y = area.y + row * (card_height + gap)

            rect = pygame.Rect(x, y, card_width, card_height)

            if rect.collidepoint(mouse_pos):
                self.selected_shop_index = index

            owned = self.game.shop_purchase_counts[character.name]
            can_buy = (
                self.game.phase == Phase.SHOP
                and owned < character.max_owned
                and self.game.spendable_points >= character.cost
            )

            trait = "NEGATIVE" if character.negative else "SAFE"

            button_text = (
                f"{character.name}\n"
                f"Cost: {character.cost} pts\n"
                f"Owned: {owned}/{character.max_owned}\n"
                f"+{character.points} pts  +${character.money}\n"
                f"{trait}"
            )

            self.add_button(
                rect,
                button_text,
                lambda i=index: self.buy_shop_option(i),
                enabled=can_buy,
            )

    def draw_shop_detail(self, area: pygame.Rect) -> None:
        if not self.game.shop_options:
            detail = "No shop options available."
        else:
            index = max(0, min(self.selected_shop_index, len(self.game.shop_options) - 1))
            character = self.game.shop_options[index]
            owned = self.game.shop_purchase_counts[character.name]
            trait = "NEGATIVE" if character.negative else "SAFE"

            pool_count = self.game.pool_counts(self.game.owned_pool).get(character.name, 0)

            detail = (
                f"{character.name}\n\n"
                f"Cost:\n"
                f"{character.cost} spendable points\n\n"
                f"Reward when drawn:\n"
                f"+{character.points} points\n"
                f"+${character.money}\n\n"
                f"Trait:\n"
                f"{trait}\n\n"
                f"Purchased:\n"
                f"{owned} / {character.max_owned}\n\n"
                f"Copies in owned pool:\n"
                f"{pool_count}\n\n"
                f"Buying this adds one copy to your owned pool."
            )

        draw_wrapped_text(self.screen, detail, self.font, TEXT, area)

    def can_upgrade_capacity(self) -> bool:
        if self.game.phase != Phase.SHOP:
            return False

        if self.game.capacity_upgrades_purchased >= len(self.game.CAPACITY_UPGRADE_COSTS):
            return False

        cost = self.game.CAPACITY_UPGRADE_COSTS[self.game.capacity_upgrades_purchased]
        return self.game.money >= cost

    # ---------- Game over screen ----------

    def draw_game_over_screen(self) -> None:
        draw_text(self.screen, "Run Complete!", self.title_font, TEXT, (32, 24))

        draw_panel(self.screen, pygame.Rect(80, 100, 1120, 460))

        draw_wrapped_text(
            self.screen,
            self.game.game_over_report(),
            self.font,
            TEXT,
            pygame.Rect(110, 130, 1060, 400),
            line_spacing=6,
        )

        self.add_button(
            pygame.Rect(240, 610, 260, 60),
            "View Final Character Pool",
            self.open_pool_screen,
        )
        self.add_button(
            pygame.Rect(520, 610, 220, 60),
            "Play Again",
            self.start_new_game,
        )
        self.add_button(
            pygame.Rect(760, 610, 220, 60),
            "Quit",
            self.quit_game,
        )

    def quit_game(self) -> None:
        self.running = False

    # ---------- Pool overlay ----------

    def draw_pool_overlay(self) -> None:
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))

        panel_rect = pygame.Rect(90, 60, 1100, 590)
        draw_panel(self.screen, panel_rect)

        draw_text(self.screen, "Character Pool / Draw Odds", self.title_font, TEXT, (120, 88))

        content_rect = pygame.Rect(120, 140, 1040, 420)
        pygame.draw.rect(self.screen, PANEL_DARK, content_rect, border_radius=8)

        report = self.game.pool_report()
        clipped_surface = self.screen.subsurface(content_rect.clip(self.screen.get_rect()))

        old_clip = self.screen.get_clip()
        self.screen.set_clip(content_rect)

        draw_wrapped_text(
            self.screen,
            report,
            self.small_font,
            TEXT,
            pygame.Rect(
                content_rect.x + 16,
                content_rect.y + 16 + self.pool_scroll,
                content_rect.width - 32,
                3000,
            ),
            line_spacing=4,
        )

        self.screen.set_clip(old_clip)

        self.add_button(
            pygame.Rect(480, 585, 300, 50),
            "Back",
            self.close_pool_screen,
        )

    # ---------- Shared drawing ----------

    def draw_top_stats(self) -> None:
        stats = (
            f"Round: {self.game.current_round}/{self.game.TOTAL_ROUNDS}    "
            f"Score: {self.game.total_score}    "
            f"Points: {self.game.spendable_points}    "
            f"Money: ${self.game.money}    "
            f"Capacity: {self.game.capacity}"
        )

        draw_text(self.screen, stats, self.font, TEXT, (32, 72))

    def draw_message_box(self) -> None:
        rect = pygame.Rect(890, 560, 360, 120)
        draw_panel(self.screen, rect)
        draw_wrapped_text(
            self.screen,
            self.message,
            self.small_font,
            TEXT,
            rect.inflate(-18, -16),
            line_spacing=4,
        )

    def add_button(
        self,
        rect: pygame.Rect,
        text: str,
        action: Callable[[], None],
        enabled: bool = True,
    ) -> None:
        button = Button(rect=rect, text=text, action=action, enabled=enabled)
        self.buttons.append(button)
        button.draw(self.screen, self.small_font)


def draw_panel(surface: pygame.Surface, rect: pygame.Rect) -> None:
    pygame.draw.rect(surface, PANEL, rect, border_radius=10)
    pygame.draw.rect(surface, BORDER, rect, width=2, border_radius=10)


def draw_text(
    surface: pygame.Surface,
    text: str,
    font: pygame.font.Font,
    color: tuple[int, int, int],
    position: tuple[int, int],
) -> None:
    rendered = font.render(text, True, color)
    surface.blit(rendered, position)


def draw_wrapped_text(
    surface: pygame.Surface,
    text: str,
    font: pygame.font.Font,
    color: tuple[int, int, int],
    rect: pygame.Rect,
    line_spacing: int = 5,
    center: bool = False,
) -> None:
    lines: list[str] = []

    for raw_line in text.splitlines():
        if raw_line.strip() == "":
            lines.append("")
            continue

        words = raw_line.split(" ")
        current_line = ""

        for word in words:
            test_line = word if current_line == "" else current_line + " " + word

            if font.size(test_line)[0] <= rect.width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(current_line)
                current_line = word

        if current_line:
            lines.append(current_line)

    line_height = font.get_linesize() + line_spacing
    total_height = len(lines) * line_height

    y = rect.y
    if center:
        y = rect.y + max(0, (rect.height - total_height) // 2)

    for line in lines:
        rendered = font.render(line, True, color)

        x = rect.x
        if center:
            x = rect.x + max(0, (rect.width - rendered.get_width()) // 2)

        surface.blit(rendered, (x, y))
        y += line_height

        if y > rect.bottom:
            break


if __name__ == "__main__":
    PygameApp().run()
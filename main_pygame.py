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


CARD_BG = (48, 44, 60)
CARD_EMPTY = (34, 32, 42)
CARD_PORTRAIT = (30, 28, 38)

SAFE_ACCENT = (78, 150, 100)
NEGATIVE_ACCENT = (185, 75, 90)

SELECTED_BORDER = (235, 205, 120)
SHOP_CARD_BG = (46, 42, 58)
SHOP_CARD_DISABLED = (48, 45, 52)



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
        draw_text(self.screen, "Manor Layout", self.font, TEXT, (50, 130))

        self.draw_manor_rooms(pygame.Rect(50, 160, 790, 350))

        draw_panel(self.screen, pygame.Rect(890, 110, 360, 430))
        draw_text(self.screen, "Round Status", self.font, TEXT, (910, 130))

        room_lines = []
        for room_name in self.game.ROOM_ORDER:
            room = self.game.rooms[room_name]
            if room.unlocked:
                negatives = self.game.room_negative_count(room_name)
                room_lines.append(
                    f"{room.name}: {len(room.occupants)}/{room.capacity} "
                    f"| Neg {negatives}/{self.game.NEGATIVE_LIMIT}"
                )
            else:
                room_lines.append(f"{room.name}: LOCKED")

        status_text = (
            f"Round rewards:\n"
            f"{self.game.round_points} points\n"
            f"${self.game.round_money}\n\n"
            f"Highest room negatives:\n"
            f"{self.game.negative_count} / {self.game.NEGATIVE_LIMIT}\n\n"
            f"Remaining draw pool:\n"
            f"{len(self.game.round_draw_pool)} copies\n\n"
            + "\n".join(room_lines)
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

    def draw_manor_rooms(self, area: pygame.Rect) -> None:
        main_hall_rect = pygame.Rect(area.x, area.y, 500, 330)
        kitchen_rect = pygame.Rect(area.x + 520, area.y, 270, 155)
        lounge_rect = pygame.Rect(area.x + 520, area.y + 175, 270, 155)

        self.draw_room_panel("Main Hall", main_hall_rect, columns=4)
        self.draw_room_panel("Kitchen", kitchen_rect, columns=3)
        self.draw_room_panel("Lounge", lounge_rect, columns=3)

        # Simple connection lines to show room flow.
        main_exit = (main_hall_rect.right, main_hall_rect.centery)
        kitchen_entry = (kitchen_rect.left, kitchen_rect.centery)
        lounge_entry = (lounge_rect.left, lounge_rect.centery)

        pygame.draw.line(self.screen, BORDER, main_exit, kitchen_entry, width=2)
        pygame.draw.line(self.screen, BORDER, main_exit, lounge_entry, width=2)

    def draw_room_panel(self, room_name: str, rect: pygame.Rect, columns: int) -> None:
        room = self.game.rooms[room_name]

        if room.unlocked:
            bg_color = PANEL_DARK
            negatives = self.game.room_negative_count(room_name)
            title = (
                f"{room.name}  {len(room.occupants)}/{room.capacity}  "
                f"Neg {negatives}/{self.game.NEGATIVE_LIMIT}"
            )
        else:
            bg_color = (22, 21, 28)
            title = f"{room.name}  LOCKED"

        pygame.draw.rect(self.screen, bg_color, rect, border_radius=10)
        pygame.draw.rect(self.screen, BORDER, rect, width=2, border_radius=10)

        title_rect = pygame.Rect(rect.x + 10, rect.y + 8, rect.width - 20, 24)
        draw_text_centered(self.screen, title, self.small_font, TEXT, title_rect)

        if not room.unlocked:
            draw_text_centered(
                self.screen,
                "Unlock from shop",
                self.small_font,
                MUTED_TEXT,
                pygame.Rect(rect.x + 12, rect.y + 52, rect.width - 24, 40),
            )
            return

        grid_rect = pygame.Rect(
            rect.x + 10,
            rect.y + 40,
            rect.width - 20,
            rect.height - 50,
        )

        self.draw_room_card_grid(room_name, grid_rect, columns)

    def draw_room_card_grid(self, room_name: str, area: pygame.Rect, columns: int) -> None:
        room = self.game.rooms[room_name]

        gap = 6
        rows = max(1, (room.capacity + columns - 1) // columns)

        card_width = (area.width - gap * (columns - 1)) // columns
        card_height = (area.height - gap * (rows - 1)) // rows

        for index in range(room.capacity):
            row = index // columns
            col = index % columns

            # Snake-like visual fill.
            # Even rows fill left-to-right, odd rows fill right-to-left.
            visual_col = col
            if row % 2 == 1:
                visual_col = columns - 1 - col

            x = area.x + visual_col * (card_width + gap)
            y = area.y + row * (card_height + gap)

            card_rect = pygame.Rect(x, y, card_width, card_height)

            if index < len(room.occupants):
                character = room.occupants[index]
                self.draw_room_slot_card(card_rect, character)
            else:
                self.draw_room_slot_card(card_rect, None)

    def draw_room_slot_card(self, rect: pygame.Rect, character) -> None:
        if character is None:
            pygame.draw.rect(self.screen, CARD_EMPTY, rect, border_radius=6)
            pygame.draw.rect(self.screen, BORDER, rect, width=1, border_radius=6)

            draw_text_centered(
                self.screen,
                "Empty",
                self.small_font,
                MUTED_TEXT,
                rect.inflate(-4, -4),
            )
            return

        accent = NEGATIVE_ACCENT if character.negative else SAFE_ACCENT
        trait = "NEG" if character.negative else "SAFE"

        pygame.draw.rect(self.screen, CARD_BG, rect, border_radius=6)
        pygame.draw.rect(self.screen, accent, rect, width=2, border_radius=6)

        name_rect = pygame.Rect(rect.x + 4, rect.y + 4, rect.width - 8, 22)
        draw_text_centered(
            self.screen,
            character.name[:14],
            self.small_font,
            TEXT,
            name_rect,
        )

        reward_rect = pygame.Rect(rect.x + 4, rect.y + 28, rect.width - 8, 20)
        draw_text_centered(
            self.screen,
            f"+{character.points} / ${character.money}",
            self.small_font,
            TEXT,
            reward_rect,
        )

        trait_rect = pygame.Rect(rect.x + 4, rect.bottom - 24, rect.width - 8, 20)
        draw_text_centered(
            self.screen,
            trait,
            self.small_font,
            accent,
            trait_rect,
        )

    def draw_character_cards(self, area: pygame.Rect) -> None:
        columns = 5
        card_gap = 14
        card_width = (area.width - card_gap * (columns - 1)) // columns
        card_height = 140

        for index in range(self.game.capacity):
            row = index // columns
            col = index % columns

            x = area.x + col * (card_width + card_gap)
            y = area.y + row * (card_height + card_gap)

            card_rect = pygame.Rect(x, y, card_width, card_height)

            if index < len(self.game.characters_in_space):
                character = self.game.characters_in_space[index]
                self.draw_character_card(card_rect, character)
            else:
                self.draw_character_card(card_rect, None)

    def draw_character_card(self, card_rect: pygame.Rect, character) -> None:
        if character is None:
            pygame.draw.rect(self.screen, CARD_EMPTY, card_rect, border_radius=10)
            pygame.draw.rect(self.screen, BORDER, card_rect, width=2, border_radius=10)

            portrait_rect = pygame.Rect(
                card_rect.x + 16,
                card_rect.y + 36,
                card_rect.width - 32,
                54,
            )
            pygame.draw.rect(self.screen, CARD_PORTRAIT, portrait_rect, border_radius=6)

            draw_text_centered(
                self.screen,
                "Empty Slot",
                self.card_font,
                MUTED_TEXT,
                pygame.Rect(card_rect.x + 8, card_rect.y + 14, card_rect.width - 16, 24),
            )

            draw_text_centered(
                self.screen,
                "Waiting...",
                self.small_font,
                MUTED_TEXT,
                pygame.Rect(card_rect.x + 8, card_rect.y + 98, card_rect.width - 16, 28),
            )

            return

        accent = NEGATIVE_ACCENT if character.negative else SAFE_ACCENT
        trait = "NEGATIVE" if character.negative else "SAFE"

        pygame.draw.rect(self.screen, CARD_BG, card_rect, border_radius=10)
        pygame.draw.rect(self.screen, accent, card_rect, width=3, border_radius=10)

        accent_bar = pygame.Rect(card_rect.x, card_rect.y, card_rect.width, 9)
        pygame.draw.rect(self.screen, accent, accent_bar, border_radius=10)

        name_rect = pygame.Rect(
            card_rect.x + 8,
            card_rect.y + 14,
            card_rect.width - 16,
            26,
        )
        draw_text_centered(self.screen, character.name, self.card_font, TEXT, name_rect)

        portrait_rect = pygame.Rect(
            card_rect.x + 16,
            card_rect.y + 44,
            card_rect.width - 32,
            42,
        )
        pygame.draw.rect(self.screen, CARD_PORTRAIT, portrait_rect, border_radius=6)
        pygame.draw.rect(self.screen, BORDER, portrait_rect, width=1, border_radius=6)

        draw_text_centered(
            self.screen,
            "portrait",
            self.small_font,
            MUTED_TEXT,
            portrait_rect,
        )

        reward_rect = pygame.Rect(
            card_rect.x + 8,
            card_rect.y + 91,
            card_rect.width - 16,
            22,
        )
        reward_text = f"+{character.points} pts   +${character.money}"
        draw_text_centered(self.screen, reward_text, self.small_font, TEXT, reward_rect)

        trait_rect = pygame.Rect(
            card_rect.x + 8,
            card_rect.y + 113,
            card_rect.width - 16,
            22,
        )
        draw_text_centered(self.screen, trait, self.small_font, accent, trait_rect)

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

        upgrade_cost = self.game.next_room_upgrade_cost()
        if upgrade_cost is None:
            upgrade_text = "Manor Fully Upgraded"
        else:
            upgrade_text = f"{self.game.next_room_upgrade_label()}\n${upgrade_cost}"

        self.add_button(
            pygame.Rect(50, 610, 250, 60),
            upgrade_text,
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

            hovered = rect.collidepoint(mouse_pos)
            if hovered:
                self.selected_shop_index = index

            owned = self.game.shop_purchase_counts[character.name]
            can_buy = (
                self.game.phase == Phase.SHOP
                and owned < character.max_owned
                and self.game.spendable_points >= character.cost
            )

            selected = index == self.selected_shop_index

            self.draw_shop_option_card(
                rect=rect,
                character=character,
                owned=owned,
                can_buy=can_buy,
                hovered=hovered,
                selected=selected,
            )

            self.register_click_area(
                rect,
                lambda i=index: self.buy_shop_option(i),
                enabled=can_buy,
            )


    def draw_shop_option_card(
        self,
        rect: pygame.Rect,
        character,
        owned: int,
        can_buy: bool,
        hovered: bool,
        selected: bool,
    ) -> None:
        is_maxed = owned >= character.max_owned
        is_negative = character.negative

        accent = NEGATIVE_ACCENT if is_negative else SAFE_ACCENT

        if can_buy:
            bg_color = SHOP_CARD_BG
        else:
            bg_color = SHOP_CARD_DISABLED

        pygame.draw.rect(self.screen, bg_color, rect, border_radius=10)

        border_color = BORDER
        border_width = 2

        if hovered or selected:
            border_color = SELECTED_BORDER
            border_width = 4

        pygame.draw.rect(self.screen, border_color, rect, width=border_width, border_radius=10)

        accent_bar = pygame.Rect(rect.x, rect.y, rect.width, 9)
        pygame.draw.rect(self.screen, accent, accent_bar, border_radius=10)

        name_rect = pygame.Rect(rect.x + 10, rect.y + 13, rect.width - 20, 26)
        draw_text_centered(self.screen, character.name, self.card_font, TEXT, name_rect)

        portrait_rect = pygame.Rect(rect.x + 18, rect.y + 44, rect.width - 36, 48)
        pygame.draw.rect(self.screen, CARD_PORTRAIT, portrait_rect, border_radius=6)
        pygame.draw.rect(self.screen, BORDER, portrait_rect, width=1, border_radius=6)

        draw_text_centered(
            self.screen,
            "portrait",
            self.small_font,
            MUTED_TEXT,
            portrait_rect,
        )

        reward_rect = pygame.Rect(rect.x + 10, rect.y + 97, rect.width - 20, 22)
        reward_text = f"+{character.points} pts   +${character.money}"
        draw_text_centered(self.screen, reward_text, self.small_font, TEXT, reward_rect)

        owned_rect = pygame.Rect(rect.x + 10, rect.y + 119, rect.width - 20, 20)
        owned_text = f"Owned {owned}/{character.max_owned}   Cost {character.cost} pts"
        draw_text_centered(self.screen, owned_text, self.small_font, MUTED_TEXT, owned_rect)

        trait = "NEGATIVE" if is_negative else "SAFE"

        if is_maxed:
            status = "MAX OWNED"
        elif can_buy:
            status = f"{trait} - CLICK TO BUY"
        else:
            status = f"{trait} - NEED POINTS"

        status_rect = pygame.Rect(rect.x + 10, rect.y + 140, rect.width - 20, 20)
        status_color = accent if can_buy else MUTED_TEXT
        draw_text_centered(self.screen, status, self.small_font, status_color, status_rect)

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

        cost = self.game.next_room_upgrade_cost()

        if cost is None:
            return False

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

    def register_click_area(
        self,
        rect: pygame.Rect,
        action: Callable[[], None],
        enabled: bool = True,
    ) -> None:
        button = Button(rect=rect, text="", action=action, enabled=enabled)
        self.buttons.append(button)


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


def draw_text_centered(
    surface: pygame.Surface,
    text: str,
    font: pygame.font.Font,
    color: tuple[int, int, int],
    rect: pygame.Rect,
) -> None:
    rendered = font.render(text, True, color)

    x = rect.x + max(0, (rect.width - rendered.get_width()) // 2)
    y = rect.y + max(0, (rect.height - rendered.get_height()) // 2)

    surface.blit(rendered, (x, y))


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
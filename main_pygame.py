from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pygame
from pygame import event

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

STATION_EMPTY = (55, 145, 75)
STATION_VALID = (80, 210, 110)
STATION_INVALID = (110, 80, 80)
STATION_OCCUPIED = (65, 95, 75)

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

        self.show_move_screen = False
        self.selected_move_location: tuple[str, int] | None = None

        self.show_pool_screen = False
        self.pool_scroll = 0
        self.selected_shop_index = 0
        self.show_upgrade_screen = False

        self.buttons: list[Button] = []
        self.running = True

        self.rearrange_mode = False

        self.dragging_move_location: tuple[str, int] | None = None
        self.dragging_character = None
        self.drag_mouse_pos = (0, 0)

        self.room_character_hitboxes = []
        self.room_drop_hitboxes = []
        self.station_drop_hitboxes = []
        self.station_character_hitboxes = []

        # Ability mode uses full character-card hitboxes. The small icon is a
        # visual cue only, which is easier to click and matches the current UI.
        self.ability_mode = False
        self.selected_ability_user_uid: int | None = None
        self.ability_user_hitboxes = []


    def open_move_screen(self) -> None:
        self.enter_rearrange_mode()

    def close_move_screen(self) -> None:
        self.show_move_screen = False
        self.selected_move_location = None

    def finish_move_screen(self) -> None:
        self.message = self.game.skip_move_opportunity()
        self.show_move_screen = False
        self.selected_move_location = None

    def select_move_character(self, room_name: str, index: int) -> None:
        self.selected_move_location = (room_name, index)

    def move_selected_character_to_room(self, destination_room_name: str) -> None:
        if self.selected_move_location is None:
            self.message = "Select a character first."
            return

        source_room_name, source_index = self.selected_move_location

        self.message = self.game.move_character_to_room(
            source_room_name,
            source_index,
            destination_room_name,
        )

        self.selected_move_location = None

        if not self.game.move_opportunity_available:
            self.show_move_screen = False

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
                    if self.ability_mode:
                        self.exit_ability_mode()
                        continue
                    elif self.rearrange_mode:
                        self.exit_rearrange_mode()
                        continue
                    elif self.show_pool_screen:
                        self.show_pool_screen = False
                        continue
                    elif self.show_upgrade_screen:
                        self.show_upgrade_screen = False
                        continue
                    elif self.show_move_screen:
                        self.show_move_screen = False
                        self.selected_move_location = None
                        continue
                    else:
                        self.running = False
                        return

                elif event.key == pygame.K_r:
                    self.toggle_rearrange_mode()

            if self.show_pool_screen and event.type == pygame.MOUSEWHEEL:
                self.pool_scroll += event.y * 28
                self.pool_scroll = min(self.pool_scroll, 0)

            if self.handle_ability_mouse_event(event):
                continue

            if self.handle_rearrange_mouse_event(event):
                continue

            for button in list(self.buttons):
                if button.handle_event(event):
                    break


    def clear_ability_state(self) -> None:
        self.ability_mode = False
        self.selected_ability_user_uid = None


    def exit_ability_mode(self) -> None:
        self.clear_ability_state()

    def clear_drag_state(self) -> None:
        self.dragging_move_location = None
        self.dragging_character = None

    def enter_rearrange_mode(self) -> None:
        self.clear_ability_state()
        if self.game.phase != Phase.ROUND:
            self.message = "You can only rearrange during a round."
            return

        if not self.game.move_opportunity_available:
            self.message = "No rearrange opportunity is currently available."
            return

        self.rearrange_mode = True
        self.show_pool_screen = False
        self.show_upgrade_screen = False
        self.show_move_screen = False
        self.clear_drag_state()

    def exit_rearrange_mode(self) -> None:
        self.rearrange_mode = False
        self.clear_drag_state()

    def finish_rearrange_opportunity(self) -> None:
        self.message = self.game.skip_move_opportunity()
        self.exit_rearrange_mode()

    def toggle_rearrange_mode(self) -> None:
        if self.rearrange_mode:
            self.exit_rearrange_mode()
        else:
            self.enter_rearrange_mode()

    def find_character_hitbox_at_pos(self, pos: tuple[int, int]):
        # Stationed characters should be checked first because their station
        # cards overlap normal room slots, something to fix later. For now, this is a simple workaround.
        for rect, room_name, occupant_index, character in reversed(self.station_character_hitboxes):
            if rect.collidepoint(pos):
                return room_name, occupant_index, character

        for rect, room_name, occupant_index, character in reversed(self.room_character_hitboxes):
            if rect.collidepoint(pos):
                return room_name, occupant_index, character

        return None
    
    def handle_ability_mouse_event(self, event: pygame.event.Event) -> bool:
        """
        Handle active ability selection and targeting.

        First click: Select a character with a usable ability.
        Second click: Select a valid target for that ability.
        """

        # Abilities can only be used during an active round.
        if self.game.phase != Phase.ROUND:
            return False

        # Prevent ability interactions while other screens are open.
        if (
            self.show_pool_screen
            or self.show_upgrade_screen
            or self.show_move_screen
        ):
            return False

        # Rearrangement and ability targeting are separate modes.
        if self.rearrange_mode:
            return False

        # Only respond to left mouse button clicks.
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return False

        # Find the character card underneath the mouse.
        clicked_result = self.find_character_hitbox_at_pos(event.pos)

        # -----------------------------------------
        # CASE 1: Already targeting with an ability.
        # -----------------------------------------
        if self.ability_mode:

            if self.selected_ability_user_uid is None:
                self.clear_ability_state()
                return True

            if clicked_result is None:
                self.message = (
                    "Select a target character, or press Esc to cancel."
                )
                return True

            _, _, target = clicked_result

            user_uid = self.selected_ability_user_uid

            # Check whether this character is a valid target.
            if not self.game.can_target_active_ability(
                user_uid,
                target.uid,
            ):
                self.message = (
                    "Invalid target for this ability. "
                    "Choose another character or press Esc."
                )
                return True

            # Execute the selected ability.
            self.message = self.game.use_active_ability(
                user_uid,
                target.uid
            )

            # Exit targeting mode after successful execution.
            self.clear_ability_state()
            return True

        # -----------------------------------------
        # CASE 2: Selecting a new ability user.
        # -----------------------------------------

        if clicked_result is None:
            return False

        _, _, character = clicked_result

        # Characters without usable abilities do nothing when clicked.
        if not self.game.character_has_usable_ability(character):
            return False

        ability_name = self.game.ability_name_for_character(character)

        # Untargeted abilities activate immediately.
        if ability_name == "Purify":

            self.message = self.game.use_active_ability(
                character.uid
            )

            self.clear_ability_state()
            return True

        # Targeted abilities enter the existing targeting mode.
        self.ability_mode = True
        self.selected_ability_user_uid = character.uid

        self.message = (
            f"{character.name} selected.\n"
            f"Click a target for {ability_name}, "
            f"or press Esc to cancel."
        )

        return True


    def find_room_drop_target_at_pos(self, pos: tuple[int, int]) -> str | None:
        for room_name, rect in reversed(self.room_drop_hitboxes):
            if rect.collidepoint(pos):
                return room_name

        return None
    
    def find_station_drop_target_at_pos(self, pos: tuple[int, int]) -> str | None:
        for station_id, rect in reversed(self.station_drop_hitboxes):
            if rect.collidepoint(pos):
                return station_id

        return None

    def handle_rearrange_mouse_event(self, event: pygame.event.Event) -> bool:
        if not self.rearrange_mode:
            return False

        if self.show_pool_screen or self.show_upgrade_screen or self.show_move_screen:
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            result = self.find_character_hitbox_at_pos(event.pos)

            if result is None:
                return False

            room_name, occupant_index, character = result

            self.dragging_move_location = (room_name, occupant_index)
            self.dragging_character = character
            self.drag_mouse_pos = event.pos

            return True

        if event.type == pygame.MOUSEMOTION:
            if self.dragging_character is not None:
                self.drag_mouse_pos = event.pos
                return True

        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.dragging_move_location is None or self.dragging_character is None:
                return False

            source_room_name, source_index = self.dragging_move_location

            destination_station_id = self.find_station_drop_target_at_pos(event.pos)

            if destination_station_id is not None:
                self.message = self.game.move_character_to_station(
                    source_room_name,
                    source_index,
                    destination_station_id,
                )
            else:
                destination_room_name = self.find_room_drop_target_at_pos(event.pos)

                if destination_room_name is None:
                    self.message = "Move canceled. Drop a character onto a room or station."
                    self.clear_drag_state()
                    return True

                self.message = self.game.move_character_to_room(
                    source_room_name,
                    source_index,
                    destination_room_name,
                )

            self.clear_drag_state()

            if not self.game.move_opportunity_available:
                self.exit_rearrange_mode()

            return True

        return False


    def draw_move_overlay(self) -> None:
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))

        panel_rect = pygame.Rect(80, 55, 1120, 610)
        draw_panel(self.screen, panel_rect)

        draw_text(self.screen, "Rearrange Manor", self.title_font, TEXT, (110, 82))

        summary = (
            f"Moves remaining: {self.game.moves_remaining}    "
            f"Select a character, then choose a destination room."
        )
        draw_text(self.screen, summary, self.font, TEXT, (110, 130))

        characters_rect = pygame.Rect(110, 175, 680, 390)
        rooms_rect = pygame.Rect(820, 175, 340, 390)

        draw_panel(self.screen, characters_rect)
        draw_panel(self.screen, rooms_rect)

        draw_text(self.screen, "Characters", self.font, TEXT, (130, 195))
        draw_text(self.screen, "Destination Rooms", self.font, TEXT, (840, 195))

        self.draw_move_character_grid(pygame.Rect(130, 230, 640, 315))
        self.draw_move_destination_rooms(pygame.Rect(840, 230, 300, 315))

        self.add_button(
            pygame.Rect(350, 590, 240, 50),
            "Close",
            self.close_move_screen,
        )

        self.add_button(
            pygame.Rect(620, 590, 300, 50),
            "Done / Skip Remaining Moves",
            self.finish_move_screen,
        )

    def draw_move_character_grid(self, area: pygame.Rect) -> None:
        locations = self.game.movable_character_locations()

        if not locations:
            draw_text_centered(
                self.screen,
                "No characters in the manor.",
                self.font,
                MUTED_TEXT,
                area,
            )
            return

        columns = 3
        gap = 8
        card_width = (area.width - gap * (columns - 1)) // columns
        card_height = 72

        for index, (room_name, occupant_index, character) in enumerate(locations):
            row = index // columns
            col = index % columns

            x = area.x + col * (card_width + gap)
            y = area.y + row * (card_height + gap)

            rect = pygame.Rect(x, y, card_width, card_height)

            if rect.bottom > area.bottom:
                break

            selected = self.selected_move_location == (room_name, occupant_index)

            self.draw_move_character_card(
                rect,
                room_name,
                occupant_index,
                character,
                selected,
            )

            self.register_click_area(
                rect,
                lambda rn=room_name, idx=occupant_index: self.select_move_character(rn, idx),
                enabled=True,
            )

    def draw_move_character_card(
        self,
        rect: pygame.Rect,
        room_name: str,
        occupant_index: int,
        character,
        selected: bool,
    ) -> None:
        accent = NEGATIVE_ACCENT if character.negative else SAFE_ACCENT

        pygame.draw.rect(self.screen, CARD_BG, rect, border_radius=8)

        border_color = SELECTED_BORDER if selected else accent
        border_width = 4 if selected else 2
        pygame.draw.rect(self.screen, border_color, rect, width=border_width, border_radius=8)

        name_rect = pygame.Rect(rect.x + 8, rect.y + 6, rect.width - 16, 20)
        draw_text_centered(
            self.screen,
            character.name[:18],
            self.small_font,
            TEXT,
            name_rect,
        )

        class_rect = pygame.Rect(rect.x + 8, rect.y + 27, rect.width - 16, 18)
        draw_text_centered(
            self.screen,
            character.character_class[:18],
            self.small_font,
            MUTED_TEXT,
            class_rect,
        )

        room_rect = pygame.Rect(rect.x + 8, rect.y + 48, rect.width - 16, 18)
        draw_text_centered(
            self.screen,
            room_name,
            self.small_font,
            accent,
            room_rect,
        )

    def draw_move_destination_rooms(self, area: pygame.Rect) -> None:
        gap = 12
        card_height = 86

        for index, room_name in enumerate(self.game.ROOM_ORDER):
            room = self.game.rooms[room_name]

            x = area.x
            y = area.y + index * (card_height + gap)

            rect = pygame.Rect(x, y, area.width, card_height)

            enabled = False

            if self.selected_move_location is not None:
                source_room_name, source_index = self.selected_move_location
                enabled = self.game.can_move_character_to_room(
                    source_room_name,
                    source_index,
                    room_name,
                )

            self.draw_move_destination_card(rect, room_name, enabled)

            self.register_click_area(
                rect,
                lambda rn=room_name: self.move_selected_character_to_room(rn),
                enabled=enabled,
            )

    def draw_move_destination_card(
        self,
        rect: pygame.Rect,
        room_name: str,
        enabled: bool,
    ) -> None:
        room = self.game.rooms[room_name]

        bg_color = SHOP_CARD_BG if enabled else SHOP_CARD_DISABLED

        pygame.draw.rect(self.screen, bg_color, rect, border_radius=8)

        mouse_pos = pygame.mouse.get_pos()
        hovered = rect.collidepoint(mouse_pos)

        border_color = SELECTED_BORDER if hovered and enabled else BORDER
        border_width = 4 if hovered and enabled else 2

        pygame.draw.rect(self.screen, border_color, rect, width=border_width, border_radius=8)

        if not room.unlocked:
            status = "LOCKED"
        elif not room.has_space():
            status = "FULL"
        else:
            status = "Can move here" if enabled else "Select character first"

        title = f"{room.name}  {len(room.occupants)}/{room.capacity}"

        title_rect = pygame.Rect(rect.x + 10, rect.y + 10, rect.width - 20, 24)
        draw_text_centered(
            self.screen,
            title,
            self.font,
            TEXT if room.unlocked else MUTED_TEXT,
            title_rect,
        )

        status_rect = pygame.Rect(rect.x + 10, rect.y + 45, rect.width - 20, 24)
        draw_text_centered(
            self.screen,
            status,
            self.small_font,
            SAFE_ACCENT if enabled else MUTED_TEXT,
            status_rect,
        )

    def draw_round_end_banner(self) -> None:
        """Notify the player when only abilities and banking remain."""

        banner_rect = pygame.Rect(30, 545, 830, 45)

        pygame.draw.rect(
            self.screen,
            PANEL_DARK,
            banner_rect,
            border_radius=8,
        )

        pygame.draw.rect(
            self.screen,
            SELECTED_BORDER,
            banner_rect,
            width=2,
            border_radius=8,
        )

        text = (
            "Drawing unavailable. "
            "Use an ability or bank the round."
        )

        draw_text_centered(
            self.screen,
            text,
            self.small_font,
            TEXT,
            banner_rect.inflate(-12, -8),
        )

    def draw_ability_banner(self) -> None:
        banner_rect = pygame.Rect(30, 545, 830, 45)

        pygame.draw.rect(self.screen, PANEL_DARK, banner_rect, border_radius=8)
        pygame.draw.rect(self.screen, SELECTED_BORDER, banner_rect, width=2, border_radius=8)

        user = None
        if self.selected_ability_user_uid is not None:
            user = self.game.character_by_uid(self.selected_ability_user_uid)

        if user is None:
            text = "ABILITY MODE: Select a target. Press Esc to cancel."
        else:
            text = (
                f"ABILITY MODE: {user.name} using {user.ability_name}. "
                f"Click a target character. Press Esc to cancel."
            )

        draw_text_centered(
            self.screen,
            text,
            self.small_font,
            TEXT,
            banner_rect.inflate(-12, -8),
        )

    def find_ability_user_at_pos(self, pos: tuple[int, int]):
        for rect, character in reversed(self.ability_user_hitboxes):
            if rect.collidepoint(pos):
                return character

        return None

    def draw_rearrange_banner(self) -> None:
        banner_rect = pygame.Rect(30, 545, 830, 45)

        pygame.draw.rect(self.screen, PANEL_DARK, banner_rect, border_radius=8)
        pygame.draw.rect(self.screen, SELECTED_BORDER, banner_rect, width=2, border_radius=8)

        text = (
            f"REARRANGE MODE: Drag characters to another room or station. "
            f"Moves remaining: {self.game.moves_remaining}. "
            f"Press R or Esc to exit."
        )

        draw_text_centered(
            self.screen,
            text,
            self.small_font,
            TEXT,
            banner_rect.inflate(-12, -8),
        )
    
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
            self.buttons = []
            self.draw_pool_overlay()
        elif self.show_upgrade_screen:
            self.buttons = []
            self.draw_upgrade_overlay()

    # Available Screen actions shown in the bottom buttons of the main game screen 

    def draw_character(self) -> None:
        self.message = self.game.draw_character()

        if self.game.phase != Phase.ROUND:
            self.clear_ability_state()
            self.exit_rearrange_mode()

    def bank_round(self) -> None:
        self.message = self.game.bank_round()

        if self.game.phase != Phase.ROUND:
            self.clear_ability_state()
            self.exit_rearrange_mode()

    def open_pool_screen(self) -> None:
        self.show_pool_screen = True
        self.show_upgrade_screen = False
        self.show_move_screen = False
        self.pool_scroll = 0

    def open_upgrade_screen(self) -> None:
        self.show_upgrade_screen = True
        self.show_pool_screen = False
        self.show_move_screen = False

    def close_pool_screen(self) -> None:
        self.show_pool_screen = False

    def buy_shop_option(self, index: int) -> None:
        self.message = self.game.buy_shop_character(index)
        self.selected_shop_index = index

    def upgrade_capacity(self) -> None:
        self.message = self.game.upgrade_capacity()

    def continue_round(self) -> None:
        self.message = self.game.continue_to_next_round()
        self.clear_ability_state()

    def start_new_game(self) -> None:
        self.game.start_new_game()
        self.message = "New game started."
        self.clear_ability_state()
        self.rearrange_mode = False
        self.clear_drag_state()
        self.show_pool_screen = False
        self.pool_scroll = 0
        self.selected_shop_index = 0
        self.show_move_screen = False
        self.selected_move_location = None

    # Main round screen, what the bulk of the game looks like

    def draw_round_screen(self) -> None:
        draw_text(self.screen, "Mysti's Manor", self.title_font, TEXT, (32, 24))

        self.draw_top_stats()

        draw_panel(self.screen, pygame.Rect(30, 110, 830, 430))
        draw_text(self.screen, "Manor Layout", self.font, TEXT, (50, 130))

        self.draw_manor_rooms(pygame.Rect(50, 160, 790, 350))

        if self.ability_mode:
            self.draw_ability_banner()
        elif self.rearrange_mode:
            self.draw_rearrange_banner()
            self.draw_station_hover_tooltip()
        elif self.game.draw_block_reason() is not None:
            self.draw_round_end_banner()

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

        if self.game.move_opportunity_available:
            move_status = f"Available, {self.game.moves_remaining} moves"
        else:
            move_status = f"In {self.game.draws_until_move_opportunity()} draws"

        status_text = (
            f"Round rewards:\n"
            f"{self.game.round_points} points\n"
            f"${self.game.round_money}\n\n"
            f"Highest room negatives:\n"
            f"{self.game.negative_count} / {self.game.NEGATIVE_LIMIT}\n\n"
            f"Remaining draw pool:\n"
            f"{len(self.game.round_draw_pool)} copies\n\n"
            f"Rearrange:\n"
            f"{move_status}\n\n"
            + "\n".join(room_lines)
        )

        if self.rearrange_mode:
            rearrange_button_text = "Done / Skip Moves"
            rearrange_button_action = self.finish_rearrange_opportunity
            rearrange_button_enabled = True
        else:
            rearrange_button_text = f"Rearrange Manor\n{self.game.moves_remaining} moves"
            rearrange_button_action = self.open_move_screen
            rearrange_button_enabled = self.game.move_opportunity_available

        self.add_button(
            pygame.Rect(910, 465, 320, 50),
            rearrange_button_text,
            rearrange_button_action,
            enabled=rearrange_button_enabled,
        )

        draw_wrapped_text(
            self.screen,
            status_text,
            self.font,
            TEXT,
            pygame.Rect(910, 170, 320, 250),
        )

        self.draw_message_box()

        draw_block_reason = self.game.draw_block_reason()

        self.add_button(
            pygame.Rect(50, 610, 220, 60),
            (
                "Draw Character"
                if draw_block_reason is None
                else "Draw Unavailable"
            ),
            self.draw_character,
            enabled=(
                draw_block_reason is None
                and not self.ability_mode
                and not self.rearrange_mode
            ),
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
        self.room_character_hitboxes = []
        self.room_drop_hitboxes = []
        self.station_drop_hitboxes = []
        self.station_character_hitboxes = []
        self.ability_user_hitboxes = []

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

        if self.dragging_character is not None:
            self.draw_dragged_character_card()

    def draw_room_panel(self, room_name: str, rect: pygame.Rect, columns: int) -> None:
        room = self.game.rooms[room_name]
        self.room_drop_hitboxes.append((room_name, rect.copy()))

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

        if self.rearrange_mode and self.dragging_move_location is not None:
            source_room_name, source_index = self.dragging_move_location
            can_drop_here = self.game.can_move_character_to_room(
                source_room_name,
                source_index,
                room_name,
            )

            if can_drop_here and rect.collidepoint(pygame.mouse.get_pos()):
                pygame.draw.rect(
                    self.screen,
                    SELECTED_BORDER,
                    rect,
                    width=4,
                    border_radius=10,
                )

        title_rect = pygame.Rect(rect.x + 10, rect.y + 8, rect.width - 20, 24)
        draw_text_centered(self.screen, title, self.small_font, TEXT, title_rect)

        if room.unlocked:
            bonus_rect = pygame.Rect(rect.x + 10, rect.y + 30, rect.width - 20, 20)
            bonus_text = self.game.room_bonus_description(room_name)
            draw_text_centered(
                self.screen,
                bonus_text[:46],
                self.small_font,
                MUTED_TEXT,
                bonus_rect,
            )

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
            rect.y + 55,
            rect.width - 20,
            rect.height - 65,
        )

        self.draw_room_card_grid(room_name, grid_rect, columns)
        self.draw_room_stations(room_name, rect)

    def draw_room_card_grid(self, room_name: str, area: pygame.Rect, columns: int) -> None:
        """Draw only the normal slots for a room.

        Stations reserve part of the room's capacity, so they are drawn
        separately by draw_room_stations().
        """

        room = self.game.rooms[room_name]

        normal_occupants = [
            (actual_index, character)
            for actual_index, character in enumerate(room.occupants)
            if character.station_id is None
        ]

        normal_capacity = self.game.normal_slot_capacity(room_name)

        if normal_capacity <= 0:
            draw_text_centered(
                self.screen,
                "Station-only room",
                self.small_font,
                MUTED_TEXT,
                area,
            )
            return

        gap = 6
        rows = max(1, (normal_capacity + columns - 1) // columns)

        card_width = (area.width - gap * (columns - 1)) // columns
        card_height = (area.height - gap * (rows - 1)) // rows

        for slot_index in range(normal_capacity):
            row = slot_index // columns
            col = slot_index % columns

            # Snake-like visual fill.
            # Even rows fill left-to-right, odd rows fill right-to-left.
            visual_col = col
            if row % 2 == 1:
                visual_col = columns - 1 - col

            x = area.x + visual_col * (card_width + gap)
            y = area.y + row * (card_height + gap)

            card_rect = pygame.Rect(x, y, card_width, card_height)

            if slot_index < len(normal_occupants):
                actual_index, character = normal_occupants[slot_index]

                # Every occupied character card has a registered hitbox.
                # The current UI mode determines how clicks are interpreted.
                #if self.rearrange_mode or self.ability_mode:
                self.room_character_hitboxes.append(
                    (card_rect.copy(), room_name, actual_index, character)
                )

                selected = self.dragging_move_location == (room_name, actual_index)

                self.draw_room_slot_card(
                    card_rect,
                    character,
                    room_name,
                    selected=selected,
                )
            else:
                self.draw_room_slot_card(
                    card_rect,
                    None,
                    room_name,
                    selected=False,
                )

    def draw_room_slot_card(
        self,
        rect: pygame.Rect,
        character,
        room_name: str,
        selected: bool = False,
    ) -> None:
        """Draw one normal or stationed character card."""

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
        if character.pacified:
            trait = "PACIFIED"
        else:
            trait = "NEG" if character.negative else "SAFE"

        pygame.draw.rect(self.screen, CARD_BG, rect, border_radius=6)
        pygame.draw.rect(self.screen, accent, rect, width=2, border_radius=6)

        if selected:
            pygame.draw.rect(
                self.screen,
                SELECTED_BORDER,
                rect,
                width=4,
                border_radius=6,
            )

        name_rect = pygame.Rect(rect.x + 4, rect.y + 4, rect.width - 8, 20)
        draw_text_centered(
            self.screen,
            character.name[:14],
            self.small_font,
            TEXT,
            name_rect,
        )

        class_rect = pygame.Rect(rect.x + 4, rect.y + 25, rect.width - 8, 18)
        draw_text_centered(
            self.screen,
            character.character_class[:12],
            self.small_font,
            MUTED_TEXT,
            class_rect,
        )

        points, money = self.game.effective_character_rewards(character, room_name)

        has_room_bonus = self.game.character_gets_room_bonus(character, room_name)
        has_station_bonus = self.game.character_gets_station_bonus(character, room_name)

        bonus_marker = ""
        if has_room_bonus:
            bonus_marker += "*"
        if has_station_bonus:
            bonus_marker += "S"

        reward_rect = pygame.Rect(rect.x + 4, rect.y + 43, rect.width - 8, 18)
        draw_text_centered(
            self.screen,
            f"+{points} / ${money}{bonus_marker}",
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
        if (
            self.game.phase == Phase.ROUND
            and not self.rearrange_mode
            and not self.ability_mode
            and self.game.character_has_usable_ability(character)
        ):
            self.ability_user_hitboxes.append((rect.copy(), character))

        self.draw_ability_icon(rect, character)
        self.draw_ability_hover_border(rect, character)

    def draw_ability_hover_border(self, rect: pygame.Rect, character) -> None:
        """Highlight ability users and valid ability targets under the mouse."""

        if character is None:
            return

        if self.game.phase != Phase.ROUND:
            return

        if self.rearrange_mode:
            return

        mouse_over = rect.collidepoint(pygame.mouse.get_pos())

        selected_user = (
            self.ability_mode
            and self.selected_ability_user_uid == character.uid
        )

        source_hover = (
            not self.ability_mode
            and mouse_over
            and self.game.character_has_usable_ability(character)
        )

        target_hover = (
            self.ability_mode
            and mouse_over
            and self.selected_ability_user_uid is not None
            and self.game.can_target_active_ability(
                self.selected_ability_user_uid,
                character.uid,
            )
        )

        if selected_user:
            pygame.draw.rect(self.screen, SELECTED_BORDER, rect, width=4, border_radius=6)
        elif source_hover or target_hover:
            pygame.draw.rect(self.screen, SELECTED_BORDER, rect, width=3, border_radius=6)

    
    def draw_dragged_character_card(self) -> None:
        if self.dragging_character is None:
            return

        mouse_x, mouse_y = self.drag_mouse_pos

        rect = pygame.Rect(mouse_x - 90, mouse_y - 36, 180, 72)
        character = self.dragging_character

        accent = NEGATIVE_ACCENT if character.negative else SAFE_ACCENT
        trait = "NEG" if character.negative else "SAFE"

        pygame.draw.rect(self.screen, CARD_BG, rect, border_radius=8)
        pygame.draw.rect(self.screen, SELECTED_BORDER, rect, width=4, border_radius=8)

        name_rect = pygame.Rect(rect.x + 8, rect.y + 6, rect.width - 16, 20)
        draw_text_centered(
            self.screen,
            character.name[:18],
            self.small_font,
            TEXT,
            name_rect,
        )

        class_rect = pygame.Rect(rect.x + 8, rect.y + 27, rect.width - 16, 18)
        draw_text_centered(
            self.screen,
            character.character_class[:18],
            self.small_font,
            MUTED_TEXT,
            class_rect,
        )

        trait_rect = pygame.Rect(rect.x + 8, rect.y + 49, rect.width - 16, 18)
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

        class_rect = pygame.Rect(
            card_rect.x + 8,
            card_rect.y + 88,
            card_rect.width - 16,
            18,
        )
        draw_text_centered(
            self.screen,
            character.character_class,
            self.small_font,
            MUTED_TEXT,
            class_rect,
        )

        reward_rect = pygame.Rect(
            card_rect.x + 8,
            card_rect.y + 106,
            card_rect.width - 16,
            18,
        )
        reward_text = f"+{character.points} pts   +${character.money}"
        draw_text_centered(self.screen, reward_text, self.small_font, TEXT, reward_rect)

        trait_rect = pygame.Rect(
            card_rect.x + 8,
            card_rect.y + 123,
            card_rect.width - 16,
            18,
        )
        draw_text_centered(self.screen, trait, self.small_font, accent, trait_rect)

    #  The Shop screen, how the panels for the purchasable characters and room space is located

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
        card_height = 175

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

        class_rect = pygame.Rect(rect.x + 10, rect.y + 116, rect.width - 20, 18)
        class_text = f"{character.character_class} | {character.ability_name}"
        draw_text_centered(self.screen, class_text, self.small_font, MUTED_TEXT, class_rect)

        owned_rect = pygame.Rect(rect.x + 10, rect.y + 134, rect.width - 20, 18)
        owned_text = f"Owned {owned}/{character.max_owned}   Cost {character.cost} pts"
        draw_text_centered(self.screen, owned_text, self.small_font, MUTED_TEXT, owned_rect)

        trait = "NEGATIVE" if is_negative else "SAFE"

        if is_maxed:
            status = "MAX OWNED"
        elif can_buy:
            status = f"{trait} - CLICK TO BUY"
        else:
            status = f"{trait} - NEED POINTS"

        status_rect = pygame.Rect(rect.x + 10, rect.y + 151, rect.width - 20, 18)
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
            archetypes = ", ".join(character.archetypes) if character.archetypes else "None"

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
                f"Class:\n"
                f"{character.character_class}\n\n"
                f"Archetypes:\n"
                f"{archetypes}\n\n"
                f"Ability:\n"
                f"{character.ability_name}\n"
                f"{character.ability_description}\n\n"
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

    # Game over screen area focused down below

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

    # The Pool overlay regarding what characters are around and their odds of being drawn 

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

    #  Shared drawing UI of the game itself, like the top stats and message box, and some helper functions for drawing cards and ability icons.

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


    def ability_icon_label(self, character) -> str:
        labels = {
            "Boot": "B",
            "Pacify": "P",
            "Purify": "PU",
            "Copy": "C",
            "Study": "S",
        }

        ability_name = self.game.ability_name_for_character(character)
        return labels.get(ability_name, "?")


    def draw_ability_icon(self, card_rect: pygame.Rect, character) -> None:
        """Draw the small ability marker on cards with unused abilities."""

        if character is None:
            return

        if self.game.phase != Phase.ROUND:
            return

        if not self.game.character_has_usable_ability(character):
            return

        icon_rect = pygame.Rect(card_rect.right - 25, card_rect.y + 4, 21, 21)

        selected = (
            self.ability_mode
            and self.selected_ability_user_uid == character.uid
        )

        bg_color = SELECTED_BORDER if selected else BUTTON
        border_color = TEXT if selected else BORDER

        pygame.draw.rect(self.screen, bg_color, icon_rect, border_radius=5)
        pygame.draw.rect(self.screen, border_color, icon_rect, width=2, border_radius=5)

        draw_text_centered(
            self.screen,
            self.ability_icon_label(character),
            self.small_font,
            TEXT,
            icon_rect,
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


    def draw_station_hover_tooltip(self) -> None:
        if not self.rearrange_mode:
            return

        mouse_pos = pygame.mouse.get_pos()
        station_id = self.find_station_drop_target_at_pos(mouse_pos)

        if station_id is None:
            return

        station = self.game.stations.get(station_id)

        if station is None:
            return

        occupant = self.game.station_occupant(station_id)

        requirements = ", ".join(station.required_archetypes)
        if not requirements:
            requirements = "Any"

        if occupant is None:
            occupied_text = "Empty"
        else:
            occupied_text = f"Occupied by: {occupant.name}"

        bonus_parts = []

        if station.point_bonus_percent > 0:
            bonus_parts.append(f"+{station.point_bonus_percent}% points")

        if station.money_bonus_percent > 0:
            bonus_parts.append(f"+{station.money_bonus_percent}% money")

        if bonus_parts:
            bonus_text = ", ".join(bonus_parts)
        else:
            bonus_text = "No bonus"

        tooltip_text = (
            f"{station.label}\n"
            f"Room: {station.room_name}\n"
            f"Requires: {requirements}\n"
            f"Bonus: {bonus_text}\n"
            f"{occupied_text}"
        )

        mouse_x, mouse_y = mouse_pos

        tooltip_rect = pygame.Rect(
            min(mouse_x + 18, SCREEN_WIDTH - 340),
            min(mouse_y + 18, SCREEN_HEIGHT - 145),
            320,
            125,
        )

        draw_panel(self.screen, tooltip_rect)

        draw_wrapped_text(
            self.screen,
            tooltip_text,
            self.small_font,
            TEXT,
            tooltip_rect.inflate(-14, -12),
            line_spacing=3,
        )

    def station_rects_for_room(
        self,
        room_name: str,
        room_rect: pygame.Rect,
    ) -> list[tuple[str, pygame.Rect]]:
        layouts = {
            "Main Hall": [
                ("main_hall_greeter_1", 24, 250, 96, 62),
                ("main_hall_arcane_1", 380, 250, 96, 62),
            ],
            "Kitchen": [
                ("kitchen_counter_1", 154, 84, 96, 56),
            ],
            "Lounge": [
                ("lounge_stage_1", 154, 84, 96, 56),
            ],
        }

        results: list[tuple[str, pygame.Rect]] = []

        for station_id, rel_x, rel_y, width, height in layouts.get(room_name, []):
            rect = pygame.Rect(
                room_rect.x + rel_x,
                room_rect.y + rel_y,
                width,
                height,
            )
            results.append((station_id, rect))

        return results

    def draw_room_stations(self, room_name: str, room_rect: pygame.Rect) -> None:
        """Draw reserved station slots for a room.

        Occupied stations reuse draw_room_slot_card(), so station occupants get
        the same ability icons and hover behavior as normal room occupants.
        """

        room = self.game.rooms[room_name]

        if not room.unlocked:
            return

        for station_id, station_rect in self.station_rects_for_room(room_name, room_rect):
            station = self.game.stations.get(station_id)

            if station is None:
                continue

            occupant = self.game.station_occupant(station_id)

            can_drop_here = False

            if self.rearrange_mode:
                self.station_drop_hitboxes.append((station_id, station_rect.copy()))

                if self.dragging_move_location is not None:
                    source_room_name, source_index = self.dragging_move_location
                    can_drop_here = self.game.can_move_character_to_station(
                        source_room_name,
                        source_index,
                        station_id,
                    )

            if occupant is not None:
                occupant_index = self.game.character_index_in_room_by_uid(
                    room_name,
                    occupant.uid,
                )

                if occupant_index is not None:
                    self.station_character_hitboxes.append(
                        (station_rect.copy(), room_name, occupant_index, occupant)
                    )

                selected = False

                if occupant_index is not None:
                    selected = self.dragging_move_location == (room_name, occupant_index)

                self.draw_room_slot_card(
                    station_rect,
                    occupant,
                    room_name,
                    selected=selected,
                )

                label_rect = pygame.Rect(
                    station_rect.x,
                    station_rect.bottom - 16,
                    station_rect.width,
                    14,
                )
                draw_text_centered(
                    self.screen,
                    station.label[:12],
                    self.small_font,
                    TEXT,
                    label_rect,
                )

                continue

            if can_drop_here:
                color = STATION_VALID
                border_color = SELECTED_BORDER
                border_width = 4
            elif self.dragging_move_location is not None:
                color = STATION_INVALID
                border_color = BORDER
                border_width = 2
            else:
                color = STATION_EMPTY
                border_color = BORDER
                border_width = 2

            pygame.draw.rect(self.screen, color, station_rect, border_radius=6)
            pygame.draw.rect(
                self.screen,
                border_color,
                station_rect,
                width=border_width,
                border_radius=6,
            )

            draw_text_centered(
                self.screen,
                station.label[:12],
                self.small_font,
                TEXT,
                pygame.Rect(
                    station_rect.x + 4,
                    station_rect.y + 4,
                    station_rect.width - 8,
                    18,
                ),
            )

            required_text = "/".join(station.required_archetypes[:2])

            bonus_parts = []

            if station.point_bonus_percent > 0:
                bonus_parts.append(f"+{station.point_bonus_percent}% pts")

            if station.money_bonus_percent > 0:
                bonus_parts.append(f"+{station.money_bonus_percent}% $")

            bonus_text = " ".join(bonus_parts)


            draw_text_centered(
                self.screen,
                required_text[:14],
                self.small_font,
                TEXT,
                pygame.Rect(
                    station_rect.x + 4,
                    station_rect.y + 28,
                    station_rect.width - 8,
                    18,
                ),
            )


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

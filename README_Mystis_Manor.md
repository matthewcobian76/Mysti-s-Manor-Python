# Mysti's Manor - Python Prototype

Mysti's Manor is a Python prototype for a roguelike-style push-your-luck manor game. The player draws characters into a manor, earns temporary point and money rewards, manages negative/risky characters, unlocks and expands rooms, buys new characters from a shop, and uses rearrange opportunities to reposition characters between rooms and special stations.

## Current Build Summary

The current prototype includes:

- A terminal version of the game loop.
- A Pygame version with a visual manor layout.
- A character pool and limited-copy round draw pool.
- Room-based placement and overflow logic.
- Negative-character danger tracking.
- Automatic banking/end-of-round behavior.
- A shop system for buying new character copies.
- Manor upgrades for unlocking and expanding rooms.
- Character classes, archetypes, and placeholder ability fields.
- Room-based passive reward bonuses.
- CharacterInstance support so each drawn copy can have its own temporary state.
- Rearrange opportunities after a set number of successful draws.
- Mouse drag-and-drop rearranging between rooms.
- Station placement / specific slot targeting.
- Station eligibility based on character archetypes.

## How to Run

From the project root, run the terminal version with:

```bash
python -m game.main
```

Run the Pygame version with:

```bash
python -m game.main_pygame
```

If running the files directly instead of as a module, use whichever command matches your folder setup:

```bash
python main.py
python main_pygame.py
```

The Pygame version requires `pygame`:

```bash
pip install pygame
```

## File Overview

### `main.py`

This is the terminal/text version of the prototype. It creates a `GameState` object and lets the player interact with the game through typed commands.

It handles the high-level terminal menu for drawing characters, banking a round, viewing pool odds, buying shop options, upgrading the manor, continuing to the next round, and starting a new game after game over.

This file is useful for quickly testing core gameplay logic without launching the Pygame interface.

### `main_pygame.py`

This is the main visual version of the prototype. It uses Pygame to draw the game screen, handle player input, and display the manor visually.

It currently handles:

- Creating the game window.
- Drawing the round screen, shop screen, game-over screen, pool overlay, and upgrade UI.
- Drawing the manor layout.
- Drawing rooms and character cards.
- Showing room bonuses and reward changes.
- Handling buttons and click areas.
- Handling keyboard input such as Escape and rearrange controls.
- Handling mouse drag-and-drop rearranging.
- Drawing station markers during rearrange mode.
- Detecting character drops onto rooms or stations.
- Showing dragged character cards while moving them.

This file should mostly focus on presentation and input. Most actual gameplay rules should stay inside `state.py`.

### `catalog.py`

This file defines the available character templates.

It contains:

- `STARTING_POOL_PLAN`, which controls the starting deck/pool.
- `SHOP_CATALOG`, which controls what characters can appear in the shop.

Each character is a `CharacterDef` and currently includes name, point reward, money reward, negative/safe trait, character class, archetypes, placeholder ability name, placeholder ability description, shop cost, and maximum owned count.

The archetype data is important for room bonuses, station eligibility, and future ability interactions.

### `models.py`

This file defines the core data models used by the game.

It currently includes:

- `Phase`: tracks whether the game is in ROUND, SHOP, or GAME_OVER.
- `CharacterDef`: a reusable character template used in the owned pool, draw pool, and shop catalog.
- `CharacterInstance`: a specific drawn copy of a character. It wraps a `CharacterDef`, has a unique `uid`, and can store temporary state such as `station_id`.
- `StationState`: represents a special station slot in a room. It stores the station ID, room name, label, archetype requirements, and occupied character UID.
- `RoomState`: represents a room in the manor, including capacity, unlock state, exits, current occupants, and overflow tracking.

### `state.py`

This is the main gameplay logic file. It owns the `GameState` class and controls the rules of the game.

It currently handles:

- Starting a new game.
- Starting and ending rounds.
- Drawing characters from the round draw pool.
- Creating unique `CharacterInstance` objects from `CharacterDef` templates.
- Inserting characters into rooms.
- Room overflow behavior.
- Room unlocks and expansions.
- Room negative-count danger checks.
- Expelling rooms when they hit the negative limit.
- Banking rounds and adding rewards to the player's total.
- Shop purchases.
- Character pool reporting.
- Round, shop, and game-over reports.
- Room bonus calculation.
- Rearrange opportunity tracking.
- Moving characters between rooms.
- Station setup, station reset, and station occupation.
- Validating whether a character can use a station.
- Moving characters into stations.
- Freeing station slots when characters are moved or expelled.

In general, gameplay rules should be added here first, then the Pygame UI should call into these methods.

## Current Gameplay Loop

1. Start a run with a starting character pool.
2. Begin a round.
3. Draw characters into the Main Hall.
4. Characters may overflow into unlocked connected rooms when rooms fill.
5. Safe characters provide rewards.
6. Negative characters provide higher-risk rewards and increase danger in their room.
7. If a room reaches the negative limit, the room is cleared and its temporary rewards are lost.
8. After enough successful draws, a rearrange opportunity becomes available.
9. During rearrange mode, the player can drag characters between rooms or into valid stations.
10. When the player banks or the draw pool runs out, temporary round rewards are added to total score, spendable points, and money.
11. The shop opens.
12. The player can buy new characters or upgrade the manor.
13. The next round begins.
14. The run ends after the final round.

## Current Room System

The manor currently contains:

- Main Hall
- Kitchen
- Lounge

Rooms can be locked, unlocked, and expanded.

Current room bonuses:

- Main Hall: neutral room with no bonus.
- Kitchen: Food, Helpful, and Greedy characters earn extra money.
- Lounge: Social, Artistic, and Friendly characters earn extra points.

## Current Station System

Stations are special placement slots inside rooms. They appear visually during rearrange mode and can only accept characters that meet their archetype requirements.

Current station behavior:

- Stations are shown as special green spots.
- Characters can be dragged onto stations during rearrange mode.
- Invalid characters are rejected.
- Stationed characters stay visually locked to the station.
- Stationed characters still count as room occupants.
- Moving a stationed character back into a room frees the station.
- Stations reset when a new round starts.
- Stations are tracked by character UID, which prevents duplicate character-copy problems.

Known current polish issue:

- The Main Hall Greeter station can overlap with normal room slots, making it slightly harder to remove a stationed character. This can be fixed later by adjusting station coordinates, resizing the station hitbox, or improving click priority.

## Next Planned Phase

### Passive Station Bonuses

The next goal is to make stations mechanically valuable, not just positional.

Planned station effects:

- Add point and money bonus fields to `StationState`.
- Add bonus definitions to each station in `STATION_PLAN`.
- Update reward calculation so stationed characters receive station bonuses.
- Display station bonuses in the UI.
- Mark station-buffed rewards with a special visual marker.

Suggested starting station bonuses:

- Main Hall Greeter: Social, Friendly, or Helpful characters receive a point bonus.
- Main Hall Arcane Spot: Magical, Spooky, or Curious characters receive a money bonus.
- Kitchen Counter: Food, Helpful, or Greedy characters receive a money bonus.
- Lounge Stage: Social, Artistic, or Friendly characters receive a point bonus.

## Future Roadmap

Possible future phases:

- Station-specific passive buffs.
- Station UI polish.
- More rooms.
- More station types.
- Active character abilities.
- Character ability UI.
- More archetype synergies.
- Better portraits or card art.
- Room upgrade choices.
- More shop variety.
- Save/load support.
- Balancing rewards, danger, and shop prices.
- Cleaner file/module separation if the project grows larger.

## Development Notes

The project is currently structured well for incremental development:

- `models.py` stores data structures.
- `catalog.py` stores character content.
- `state.py` stores gameplay rules.
- `main.py` provides quick terminal testing.
- `main_pygame.py` provides the visual player-facing version.

A good rule for future work:

1. Add the data model first.
2. Add gameplay rules in `state.py`.
3. Test in the terminal if possible.
4. Add or update Pygame visuals in `main_pygame.py`.
5. Test the full visual flow.

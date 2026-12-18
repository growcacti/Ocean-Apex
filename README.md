# Ocean Apex — Endless Fish Survival

An expanded, standalone Pygame game based on your original fish game concept.
The original fish sprite sheet is bundled unmodified as assets/fish.png.
The four compact ocean backgrounds are mirrored texture crops from your supplied
8000 × 8000 ocean map. The full 45 MB original map is not necessary to run the
new game and is not duplicated in this package.

## Start on MX Linux

Extract the entire ZIP to a folder, then open a terminal in the Ocean_Apex folder.

If Pygame is already installed for your Python:

    python3 fishl.py

If not, install it without modifying system Python:

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python fishl.py

If MX Linux reports that venv is missing, install python3-venv from Synaptic
or your distribution's package manager, then retry. The supplied run_linux.sh
can also be run from the folder after making it executable; it selects the local
virtual environment if present.

## Windows

With Python and its launcher installed, open a terminal in the game folder:

    py -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe fishl.py

## Controls

- Arrow keys or WASD: swim in any direction.
- Space or hold left mouse button: boost; release to refill the boost meter.
- M: switch between keyboard and mouse-follow movement.
- P or Escape: pause/resume.
- F11: toggle fullscreen.
- Enter: start/retry; R from pause or game over: return to menu.
- Click the menu buttons or use arrow keys to choose a fish color and difficulty.

## How to play

Green dots mark fish small enough for you to eat, red marks fish capable of
biting you, and gold marks fish of similar size. A fish must be at least about
13% wider than another to eat it. Collide with smaller fish to consume them.
Every computer-controlled fish uses the same size rule, hunts prey, flees
predators, and grows by eating. The player has hearts and a brief grace period
after taking damage, to make survival less frustrating.

Fish mass grows according to the area of the food eaten rather than adding
width directly. The camera automatically zooms as the player grows. Swim
indefinitely in any direction: new fish spawn near the edges of the view,
while distant fish are removed to keep performance manageable. The local radar
and largest-nearby indicator describe this active area, not a persistent global
fish population.

## Progression

| Level | Rank | Environment |
| --- | --- | --- |
| 1 | Hatchling | Sunlit Lagoon |
| 2 | Reef Runner | Sunlit Lagoon; jellyfish appear |
| 3 | Hunter | Coral Gardens; Leviathan encounter |
| 4 | Reef Champion | Coral Gardens |
| 5 | Ocean Hunter | Bluewater |
| 6 | Deepwater Giant | Bluewater; Leviathan encounter |
| 7 | Leviathan | Twilight Sea |
| 8 | Ocean Apex | Twilight Sea |
| 9+ | Ocean Apex | Endless higher levels; more giant encounters |

Each level has a size target, a score bonus, one heart restored up to the
maximum, and a boost refill. Reaching the Apex rank does not end the game.
You can continue to grow and chase a higher score. The target sizes are game
units, not real-world measurements. Giant red fish (gold ring) award a large
bonus when eaten, but may leave the active area if you swim away.

## Events and items

- Feeding frenzy: extra small fish arrive.
- Ocean current: water pushes fish sideways.
- Predator migration: a wave of bigger predators.
- Pearl shoal: extra valuable pearls.
- Gold pearl: score bonus.
- Green cross: restores a heart, up to your maximum.
- Blue lightning: replenishes boost.
- Pink jellyfish: sting on contact from level 2 onward.
- Feeding combo: eat several fish quickly to multiply your meal points.

The game remembers your session records (score, highest level, largest size)
in your local user data directory. It does not write to the original ZIP.
No web access is required while playing.

## Testing

    python3 fishl.py --self-test

This uses a dummy SDL display and checks rendering, fish eating/growth,
level changes, giant encounters, damage, pickups, world movement, population
limits and record storage. The game is built around Pygame 2.6 and was tested
with Python 3.12 on Linux. Windows and the user's desktop installation were
not directly tested.



I like to thank https://opengameart.org/ 
for the sprite sheet 
and Al Sweigart as I modified his squrrel game for this game

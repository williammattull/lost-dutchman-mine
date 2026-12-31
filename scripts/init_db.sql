-- Lost Dutchman Mine MUD - Initial Database Schema

-- Players table
CREATE TABLE IF NOT EXISTS players (
    id SERIAL PRIMARY KEY,
    username VARCHAR(32) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN DEFAULT TRUE
);

-- Characters table (each player can have one character for now)
CREATE TABLE IF NOT EXISTS characters (
    id SERIAL PRIMARY KEY,
    player_id INTEGER REFERENCES players(id) ON DELETE CASCADE,
    name VARCHAR(32) NOT NULL,

    -- Survival stats (0-100)
    hunger INTEGER DEFAULT 100 CHECK (hunger >= 0 AND hunger <= 100),
    thirst INTEGER DEFAULT 100 CHECK (thirst >= 0 AND thirst <= 100),
    health INTEGER DEFAULT 100 CHECK (health >= 0 AND health <= 100),
    fatigue INTEGER DEFAULT 0 CHECK (fatigue >= 0 AND fatigue <= 100),

    -- Economy
    money DECIMAL(10, 2) DEFAULT 50.00,
    bank_balance DECIMAL(10, 2) DEFAULT 0.00,

    -- Location
    current_room_id INTEGER DEFAULT 1,

    -- Staked the Lost Dutchman Mine but not registered it in town yet
    claim_staked BOOLEAN NOT NULL DEFAULT FALSE,

    -- What Zeke Tuttle remembers about them
    met_zeke BOOLEAN NOT NULL DEFAULT FALSE,
    deaths INTEGER NOT NULL DEFAULT 0,

    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_played TIMESTAMP WITH TIME ZONE,

    UNIQUE(player_id)
);

-- Upgrade existing databases. The game server also does this at startup.
ALTER TABLE characters ADD COLUMN IF NOT EXISTS claim_staked BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE characters ADD COLUMN IF NOT EXISTS met_zeke BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE characters ADD COLUMN IF NOT EXISTS deaths INTEGER NOT NULL DEFAULT 0;

-- Progress on jobs from the notice board
CREATE TABLE IF NOT EXISTS character_jobs (
    id SERIAL PRIMARY KEY,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    job_id VARCHAR(32) NOT NULL,
    status VARCHAR(16) NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0,
    times_done INTEGER NOT NULL DEFAULT 0,
    finished_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT unique_character_job UNIQUE (character_id, job_id)
);

-- Registered claims on the Lost Dutchman Mine: the hall of fame
CREATE TABLE IF NOT EXISTS mine_claims (
    id SERIAL PRIMARY KEY,
    character_id INTEGER UNIQUE REFERENCES characters(id) ON DELETE SET NULL,
    character_name VARCHAR(32) NOT NULL,
    registered_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Rooms table
CREATE TABLE IF NOT EXISTS rooms (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    description_night TEXT,
    room_type VARCHAR(32) DEFAULT 'town',  -- town, wilderness, cave, mine

    -- For wilderness rooms
    x_coord INTEGER,
    y_coord INTEGER,
    terrain VARCHAR(32),  -- desert, mountain, river, road

    UNIQUE(x_coord, y_coord)
);

-- Room exits
CREATE TABLE IF NOT EXISTS room_exits (
    id SERIAL PRIMARY KEY,
    from_room_id INTEGER REFERENCES rooms(id) ON DELETE CASCADE,
    to_room_id INTEGER REFERENCES rooms(id) ON DELETE CASCADE,
    direction VARCHAR(16) NOT NULL,  -- north, south, east, west, up, down, enter, exit

    UNIQUE(from_room_id, direction)
);

-- Items definition table
CREATE TABLE IF NOT EXISTS item_definitions (
    id SERIAL PRIMARY KEY,
    name VARCHAR(64) NOT NULL,
    description TEXT,
    category VARCHAR(32) NOT NULL,  -- food, tool, weapon, ammo, ore, misc
    weight DECIMAL(5, 2) DEFAULT 1.0,
    base_price DECIMAL(10, 2),
    is_stackable BOOLEAN DEFAULT FALSE,

    -- Tool/weapon specific
    durability INTEGER,
    damage INTEGER,

    -- Food specific
    hunger_restore INTEGER,
    thirst_restore INTEGER,

    UNIQUE(name)
);

-- Character inventory
CREATE TABLE IF NOT EXISTS character_inventory (
    id SERIAL PRIMARY KEY,
    character_id INTEGER REFERENCES characters(id) ON DELETE CASCADE,
    item_definition_id INTEGER REFERENCES item_definitions(id),
    quantity INTEGER DEFAULT 1,
    condition INTEGER DEFAULT 100,  -- 0-100 durability
    is_equipped BOOLEAN DEFAULT FALSE,
    water INTEGER,  -- canteens only: drinks held (NULL = full)
    water_tainted BOOLEAN NOT NULL DEFAULT FALSE  -- canteens only
);

-- Upgrade existing databases: players may carry two of the same item. The
-- game server also does this at startup. (Postgres cut the name to 63 characters.)
ALTER TABLE character_inventory DROP CONSTRAINT IF EXISTS
    character_inventory_character_id_item_definition_id_conditi_key;

-- Upgrade existing databases that were created before water tracking
ALTER TABLE character_inventory ADD COLUMN IF NOT EXISTS water INTEGER;
ALTER TABLE character_inventory ADD COLUMN IF NOT EXISTS water_tainted BOOLEAN NOT NULL DEFAULT FALSE;

-- Room items (items on the ground)
CREATE TABLE IF NOT EXISTS room_items (
    id SERIAL PRIMARY KEY,
    room_id INTEGER REFERENCES rooms(id) ON DELETE CASCADE,
    item_definition_id INTEGER REFERENCES item_definitions(id),
    quantity INTEGER DEFAULT 1,
    condition INTEGER DEFAULT 100,
    water INTEGER,  -- canteens only, as in character_inventory
    water_tainted BOOLEAN NOT NULL DEFAULT FALSE  -- canteens only
);

-- Upgrade existing databases that were created before dropped canteens kept
-- their water. The game server also does this at startup.
ALTER TABLE room_items ADD COLUMN IF NOT EXISTS water INTEGER;
ALTER TABLE room_items ADD COLUMN IF NOT EXISTS water_tainted BOOLEAN NOT NULL DEFAULT FALSE;

-- NPCs definition
CREATE TABLE IF NOT EXISTS npc_definitions (
    id SERIAL PRIMARY KEY,
    name VARCHAR(64) NOT NULL,
    description TEXT,
    npc_type VARCHAR(32) NOT NULL,  -- shopkeeper, hostile, friendly
    dialogue TEXT,

    -- Combat stats (for hostile NPCs)
    health INTEGER DEFAULT 100,
    damage INTEGER DEFAULT 10,

    -- Economy (for shopkeepers)
    buys_categories TEXT,  -- JSON string of categories
    sells_items TEXT       -- JSON string of item IDs
);

-- NPC instances in rooms
CREATE TABLE IF NOT EXISTS room_npcs (
    id SERIAL PRIMARY KEY,
    room_id INTEGER REFERENCES rooms(id) ON DELETE CASCADE,
    npc_definition_id INTEGER REFERENCES npc_definitions(id),
    is_alive BOOLEAN DEFAULT TRUE,
    current_health INTEGER
);

-- Remove copies left by earlier runs of this script, then prevent new ones
DELETE FROM room_npcs a USING room_npcs b
WHERE a.id > b.id
  AND a.room_id = b.room_id
  AND a.npc_definition_id = b.npc_definition_id;
CREATE UNIQUE INDEX IF NOT EXISTS unique_room_npc ON room_npcs(room_id, npc_definition_id);

-- Sessions table for active connections
CREATE TABLE IF NOT EXISTS sessions (
    id SERIAL PRIMARY KEY,
    player_id INTEGER REFERENCES players(id) ON DELETE CASCADE,
    session_token VARCHAR(255) UNIQUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN DEFAULT TRUE
);

-- Explored cells table for fog-of-war tracking
CREATE TABLE IF NOT EXISTS explored_cells (
    id SERIAL PRIMARY KEY,
    character_id INTEGER REFERENCES characters(id) ON DELETE CASCADE,
    x_coord INTEGER NOT NULL,
    y_coord INTEGER NOT NULL,
    discovered_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    discovered_landmark BOOLEAN DEFAULT FALSE,

    UNIQUE(character_id, x_coord, y_coord)
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_characters_player_id ON characters(player_id);
CREATE INDEX IF NOT EXISTS idx_characters_current_room ON characters(current_room_id);
CREATE INDEX IF NOT EXISTS idx_room_exits_from_room ON room_exits(from_room_id);
CREATE INDEX IF NOT EXISTS idx_character_inventory_char ON character_inventory(character_id);
CREATE INDEX IF NOT EXISTS idx_room_items_room ON room_items(room_id);
CREATE INDEX IF NOT EXISTS idx_sessions_player ON sessions(player_id);
CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(session_token);
CREATE INDEX IF NOT EXISTS idx_explored_cells_char ON explored_cells(character_id);
CREATE INDEX IF NOT EXISTS idx_rooms_wilderness ON rooms(room_type) WHERE room_type = 'wilderness';

-- ============================================================================
-- TOWN OF GOLDFIELD - Initial Room Data
-- ============================================================================

-- Room 1: Town Square (central hub)
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(1, 'Town Square',
'You stand in the dusty town square of Goldfield, Arizona. The blazing sun beats down on the wooden buildings surrounding you. A large wooden signpost stands in the center, its arrows pointing to various establishments, and a stone well stands beside it where travelers fill their canteens. To the north, the Saloon''s swinging doors beckon with promises of cool drinks. The Mercantile sits to the east, its windows displaying mining supplies. The Livery Stable is to the west, where horses whinny and stomp. A dusty road leads south toward the desert wilderness.',
'You stand in the quiet town square of Goldfield. Oil lamps flicker in the windows of nearby buildings, casting dancing shadows on the dusty ground. The stone well by the signpost glints in the lamplight. The Saloon to the north still shows signs of life with piano music drifting out. The Mercantile to the east is dark and shuttered. The Livery Stable to the west is quiet save for the occasional snort of a sleeping horse. The road south disappears into the darkness of the desert.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- Room 2: The Dusty Nugget Saloon
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(2, 'The Dusty Nugget Saloon',
'You push through the swinging doors into the Dusty Nugget Saloon. The smell of whiskey and tobacco smoke fills the air. A long wooden bar runs along the west wall, attended by a mustachioed bartender polishing glasses. Several round tables are scattered about, where grizzled prospectors swap tales of gold and glory. A poker table in the corner catches your eye, where a well-dressed man shuffles cards with practiced ease. Stairs along the east wall lead up to rooms for rent.',
'The Dusty Nugget is alive with activity even at this late hour. Oil lamps cast a warm glow over the patrons bellied up to the bar. The piano player in the corner hammers out a lively tune while prospectors drink away their worries. The poker game in the corner continues, the well-dressed dealer''s eyes gleaming in the lamplight. The stairs to the sleeping rooms look particularly inviting after a long day.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- Room 3: Mercantile / General Store
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(3, 'Henderson''s Mercantile',
'You enter Henderson''s Mercantile, the scent of leather and lamp oil greeting you. Shelves line every wall, packed with supplies a prospector could need: pickaxes, shovels, gold pans, canteens, and canned goods. A glass display case near the register holds ammunition and a few firearms. Behind the counter, Mr. Henderson, a portly man with spectacles, watches customers with a merchant''s keen eye. A sign on the wall reads "Fair Prices - No Credit."',
'The Mercantile is closed for the night. Through the windows, you can barely make out the shadowy shapes of merchandise on the shelves. A "CLOSED" sign hangs on the door, and the windows are dark. Mr. Henderson has gone home for the evening.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- Room 4: Livery Stable
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(4, 'Murphy''s Livery Stable',
'You enter the Livery Stable, where the smell of hay and horses fills your nostrils. Several stalls line both sides of the building, housing horses and a few sturdy burros perfect for hauling supplies into the mountains. Old Murphy, the weathered stable master, sits on a hay bale whittling a piece of wood. He looks up with a gap-toothed grin. "Need a burro, stranger? Best pack animals in the territory!"',
'The Livery Stable is quiet in the darkness. Horses snuffle and shift in their stalls, and the burros stand sleeping on their feet. A single lantern burns near the entrance, where Old Murphy has left a bell to ring for late-night service. The smell of hay and manure hangs heavy in the still night air.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- Room 5: Assay Office
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(5, 'Territorial Assay Office',
'You step into the Assay Office, a small but official-looking building. A brass scale sits prominently on the counter, used for weighing gold ore. Maps of the territory cover the walls, some marking known mining claims. Behind the counter, the Assayer, a serious man with ink-stained fingers, examines a rock sample through a magnifying glass. A sign lists the fees: "Ore Assaying - $2.00, Claim Registration - $25.00."',
'The Assay Office is closed and dark. A small sign indicates hours of operation: "8 AM to 5 PM, Monday through Saturday." Through the barred window, you can see the gleam of the brass scale on the counter, waiting for tomorrow''s hopeful prospectors.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- Room 6: Bank of Goldfield
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(6, 'Bank of Goldfield',
'You enter the Bank of Goldfield, the most solidly built structure in town. Iron bars protect the teller windows, and a massive safe dominates the back wall. The bank manager, a thin man in a crisp suit, oversees operations with a hawkish gaze. A clerk sits ready to assist customers with deposits and withdrawals. A small sign warns: "Deposits held over 30 days subject to 5% storage fee."',
'The Bank of Goldfield is locked up tight for the night. Heavy iron shutters cover the windows, and the thick oak door is secured with multiple locks. A deputy occasionally walks by on patrol, keeping an eye on the town''s wealth. No banking business tonight.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- Room 7: Sheriff's Office / Jail
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(7, 'Sheriff''s Office',
'You enter the Sheriff''s Office, a sturdy building with stone walls. Wanted posters paper one wall, offering rewards for various desperados. Sheriff Tom Brennan sits behind a heavy wooden desk, his star gleaming on his vest and a Colt revolver on his hip. Through a doorway, you can see the iron bars of the jail cells. The Sheriff eyes you appraisingly. "Stayin'' out of trouble, I hope?"',
'The Sheriff''s Office never truly closes. A deputy sits at the desk, feet up, reading a newspaper by lamplight. The wanted posters flutter slightly in the draft from under the door. From the cells in back, you might hear the occasional snore of a sleeping drunk. Law never sleeps in Goldfield.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- Room 8: Goldfield Gazette (Newspaper Office)
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(8, 'Goldfield Gazette',
'You enter the office of the Goldfield Gazette, the town''s newspaper. The smell of ink permeates the air. A large printing press dominates the room, surrounded by stacks of paper and trays of metal type. The editor, Miss Sarah Wells, looks up from her desk where she''s scribbling notes. "Looking for news, stranger? Or perhaps you''ve got a story for me?" Past editions line the walls, full of tales of gold strikes and frontier justice.',
'The Gazette office is dark, the printing press silent for the night. Through the window, you can see stacks of tomorrow''s edition waiting to be distributed. A single candle burns in the back room where Miss Wells is likely burning the midnight oil on her next story.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- Room 9: Doctor's Office
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(9, 'Doc Morrison''s Office',
'You enter Doc Morrison''s medical office. The sharp smell of carbolic acid stings your nose. Medical instruments gleam on a side table, and shelves hold bottles of various medicines and tonics. A examination table with leather restraints sits ominously in the center of the room. Doc Morrison, a graying man with kind eyes and steady hands, looks up from a medical text. "Not feeling well? Snake bite? Mining accident? I''ve seen it all."',
'A lamp burns in Doc Morrison''s window - the doctor is known to be available for emergencies at all hours. The sign on his door reads "Ring bell for emergencies." Through the window, you can see the Doc reading by lamplight, always ready for the next patient.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- Room 10: Desert Road (Exit from town, transition to wilderness)
INSERT INTO rooms (id, name, description, description_night, room_type) VALUES
(10, 'Desert Road',
'You stand on the dusty road leading out of Goldfield. Behind you to the north, the buildings of town shimmer in the heat. Before you stretches the vast Sonoran Desert, dotted with saguaro cacti and scrub brush. The Superstition Mountains loom in the distance, their peaks hiding the legendary Lost Dutchman Mine. A weathered signpost warns: "DANGER - Rattlesnakes, Bandits, and Harsh Conditions Ahead. Travel at Your Own Risk."',
'You stand on the road at the edge of town. The lights of Goldfield flicker behind you to the north. Ahead, the desert is a sea of darkness under the stars. The Superstition Mountains are barely visible as a darker mass against the sky. Coyotes howl in the distance. Only a fool would venture into the desert at night.',
'town')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    description_night = EXCLUDED.description_night;

-- ============================================================================
-- ROOM EXITS - Connections between rooms
-- ============================================================================

-- Town Square exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(1, 2, 'north'),     -- To Saloon
(1, 3, 'east'),      -- To Mercantile
(1, 4, 'west'),      -- To Livery
(1, 10, 'south')     -- To Desert Road
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Saloon exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(2, 1, 'south'),     -- Back to Town Square
(2, 1, 'exit')       -- Alternative exit
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Mercantile exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(3, 1, 'west'),      -- Back to Town Square
(3, 1, 'exit'),      -- Alternative exit
(3, 5, 'north')      -- To Assay Office (next door)
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Livery Stable exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(4, 1, 'east'),      -- Back to Town Square
(4, 1, 'exit')       -- Alternative exit
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Assay Office exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(5, 3, 'south'),     -- To Mercantile
(5, 1, 'west'),      -- To Town Square
(5, 1, 'exit'),      -- Alternative exit
(5, 6, 'north')      -- To Bank
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Bank exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(6, 5, 'south'),     -- To Assay Office
(6, 1, 'exit'),      -- Back to main area
(6, 7, 'east')       -- To Sheriff's Office
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Sheriff's Office exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(7, 6, 'west'),      -- To Bank
(7, 1, 'south'),     -- To Town Square area
(7, 1, 'exit'),      -- Alternative exit
(7, 8, 'east')       -- To Gazette
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Gazette exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(8, 7, 'west'),      -- To Sheriff's Office
(8, 9, 'south'),     -- To Doctor's Office
(8, 1, 'exit')       -- Back to Town Square area
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Doctor's Office exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(9, 8, 'north'),     -- To Gazette
(9, 1, 'west'),      -- To Town Square
(9, 1, 'exit')       -- Alternative exit
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Desert Road exits
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(10, 1, 'north')     -- Back to Town Square
-- South exit will lead to wilderness (to be added in Phase 4)
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- Add "enter" commands from Town Square to buildings
INSERT INTO room_exits (from_room_id, to_room_id, direction) VALUES
(1, 2, 'enter saloon'),
(1, 3, 'enter mercantile'),
(1, 3, 'enter store'),
(1, 4, 'enter livery'),
(1, 4, 'enter stable')
ON CONFLICT (from_room_id, direction) DO NOTHING;

-- ============================================================================
-- ITEM DEFINITIONS - All items in the game
-- ============================================================================

-- Tools
INSERT INTO item_definitions (id, name, description, category, weight, base_price, durability, is_stackable) VALUES
(1, 'Gold Pan', 'A sturdy metal pan for sifting river sediment. Essential for gold panning.', 'tool', 2.0, 10.00, 100, false),
(2, 'Pickaxe', 'A heavy pickaxe for breaking rock. Required for mining.', 'tool', 8.0, 30.00, 100, false),
(3, 'Shovel', 'A reliable shovel for digging. Useful for mining operations.', 'tool', 6.0, 8.00, 100, false),
(4, 'Fishing Pole', 'A simple cane pole with line. Good for catching fish.', 'tool', 3.0, 4.00, 100, false),
(5, 'Lantern', 'An oil lantern that illuminates dark caves and mines.', 'tool', 2.0, 6.00, 100, false),
(6, 'Compass', 'A brass compass for navigation in the wilderness.', 'tool', 0.5, 10.00, NULL, false),
(7, 'Rope', 'Fifty feet of sturdy hemp rope. Useful for climbing.', 'tool', 5.0, 3.00, 100, false)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight,
    base_price = EXCLUDED.base_price,
    durability = EXCLUDED.durability;

-- Containers
INSERT INTO item_definitions (id, name, description, category, weight, base_price, is_stackable) VALUES
(10, 'Canteen', 'A leather-wrapped canteen that holds 6 drinks of water. Essential for desert travel. Use FILL at a river, oasis, well or the saloon.', 'container', 1.0, 3.00, false),
(11, 'Large Canteen', 'A large canteen that holds twice as much water as a regular one (12 drinks).', 'container', 1.5, 6.00, false),
(12, 'Saddlebag', 'Leather saddlebags for extra storage when traveling.', 'container', 4.0, 12.00, false)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight,
    base_price = EXCLUDED.base_price;

-- Weapons and Ammo
INSERT INTO item_definitions (id, name, description, category, weight, base_price, durability, damage) VALUES
(20, 'Colt Revolver', 'A .45 caliber Colt Single Action Army revolver. The gun that won the West.', 'weapon', 3.0, 25.00, 100, 25),
(21, 'Hunting Knife', 'A sharp hunting knife. Good for skinning game and self-defense.', 'weapon', 1.0, 8.00, 100, 10),
(22, 'Rifle', 'A Winchester lever-action rifle. Excellent for hunting and long-range combat.', 'weapon', 8.0, 45.00, 100, 35)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight,
    base_price = EXCLUDED.base_price,
    durability = EXCLUDED.durability,
    damage = EXCLUDED.damage;

INSERT INTO item_definitions (id, name, description, category, weight, base_price, is_stackable) VALUES
(25, 'Revolver Ammunition', 'A box of .45 caliber bullets. Contains 20 rounds.', 'ammo', 0.5, 2.00, true),
(26, 'Rifle Ammunition', 'A box of rifle cartridges. Contains 15 rounds.', 'ammo', 0.8, 3.00, true)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight,
    base_price = EXCLUDED.base_price,
    is_stackable = EXCLUDED.is_stackable;

-- Food Items
INSERT INTO item_definitions (id, name, description, category, weight, base_price, is_stackable, hunger_restore) VALUES
(30, 'Beef Jerky', 'Dried strips of seasoned beef. Keeps well on long journeys.', 'food', 0.3, 1.00, true, 15),
(31, 'Hardtack', 'A hard, dry biscuit. Not tasty but filling and lasts forever.', 'food', 0.2, 0.50, true, 10),
(32, 'Canned Beans', 'A tin of beans. A prospector''s staple.', 'food', 1.0, 1.50, true, 25),
(33, 'Canned Peaches', 'Sweet canned peaches. A rare treat in the desert.', 'food', 1.0, 2.00, true, 20),
(34, 'Fresh Bread', 'A loaf of fresh-baked bread from the bakery.', 'food', 0.5, 0.75, true, 20),
(35, 'Cooked Fish', 'A freshly cooked fish. Delicious and nutritious.', 'food', 0.8, 1.00, true, 30),
(36, 'Snake Meat', 'Cooked rattlesnake meat. Tastes like chicken.', 'food', 0.5, 0.50, true, 20),
(37, 'Raw Fish', 'A fresh fish. Henderson will buy it, or you can eat it as is.', 'food', 0.8, 1.50, true, 10)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight,
    base_price = EXCLUDED.base_price,
    is_stackable = EXCLUDED.is_stackable,
    hunger_restore = EXCLUDED.hunger_restore;

-- Drink Items
INSERT INTO item_definitions (id, name, description, category, weight, base_price, is_stackable, thirst_restore) VALUES
(40, 'Whiskey Bottle', 'A bottle of frontier whiskey. Burns going down.', 'drink', 1.5, 2.00, true, 10),
(41, 'Water', 'Clean drinking water. Fill your canteen at rivers.', 'drink', 0.0, 0.00, true, 25),
(42, 'Sarsaparilla', 'A refreshing bottle of sarsaparilla soda.', 'drink', 0.5, 0.50, true, 20),
(43, 'Coffee', 'Hot black coffee. Helps with fatigue.', 'drink', 0.3, 0.25, true, 15)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight,
    base_price = EXCLUDED.base_price,
    is_stackable = EXCLUDED.is_stackable,
    thirst_restore = EXCLUDED.thirst_restore;

-- Ore and Valuables
INSERT INTO item_definitions (id, name, description, category, weight, base_price, is_stackable) VALUES
(50, 'Gold Nugget', 'A small nugget of pure gold. Worth its weight at the assay office.', 'ore', 0.2, 20.00, true),
(51, 'Gold Dust', 'Fine particles of gold. Collected from panning.', 'ore', 0.1, 4.00, true),
(52, 'Gold Ore', 'Raw rock containing gold deposits. Needs assaying.', 'ore', 2.0, 19.00, true),
(53, 'Silver Ore', 'Raw rock containing silver deposits.', 'ore', 2.5, 11.00, true),
(54, 'Copper Ore', 'Raw rock containing copper deposits.', 'ore', 3.0, 5.00, true),
(55, 'Quartz Crystal', 'A beautiful quartz crystal. Sometimes contains gold.', 'ore', 1.0, 6.00, true)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight,
    base_price = EXCLUDED.base_price,
    is_stackable = EXCLUDED.is_stackable;

-- Map Pieces
INSERT INTO item_definitions (id, name, description, category, weight, base_price, is_stackable) VALUES
(60, 'Map Piece (NE)', 'A torn piece of an old map. Shows the northeastern section of the Superstitions.', 'map', 0.1, NULL, false),
(61, 'Map Piece (NW)', 'A torn piece of an old map. Shows the northwestern section of the Superstitions.', 'map', 0.1, NULL, false),
(62, 'Map Piece (SE)', 'A torn piece of an old map. Shows the southeastern section of the Superstitions.', 'map', 0.1, NULL, false),
(63, 'Map Piece (SW)', 'A torn piece of an old map. Shows the southwestern section of the Superstitions.', 'map', 0.1, NULL, false)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight;

-- Miscellaneous Items
INSERT INTO item_definitions (id, name, description, category, weight, base_price, is_stackable) VALUES
(70, 'Tobacco Pouch', 'A leather pouch of rolling tobacco.', 'misc', 0.2, 1.00, true),
(71, 'Playing Cards', 'A worn deck of playing cards. Good for poker.', 'misc', 0.1, 0.50, false),
(72, 'Lucky Horseshoe', 'An old horseshoe. Some say it brings luck.', 'misc', 1.0, 0.25, false),
(73, 'Mining Claim Deed', 'An official deed for a mining claim.', 'misc', 0.0, 25.00, false),
(74, 'Wanted Poster', 'A wanted poster for a local outlaw.', 'misc', 0.0, NULL, false),
(75, 'Newspaper', 'Today''s edition of the Goldfield Gazette.', 'misc', 0.1, 0.05, false),
(76, 'Stolen Goods', 'Loot taken from a bandit. Henderson will buy it, no questions asked.', 'misc', 1.0, 8.00, true)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight,
    base_price = EXCLUDED.base_price,
    is_stackable = EXCLUDED.is_stackable;

-- Things carried for a job on the notice board
INSERT INTO item_definitions (id, name, description, category, weight, base_price, is_stackable) VALUES
(77, 'Henderson''s Parcel', 'A parcel of bottles wrapped in brown paper, addressed to Doc Morrison.', 'misc', 2.0, NULL, false),
(78, 'Sealed Box', 'A small wooden box, nailed shut. Someone has drilled a row of tiny air holes in one side, and something inside is moving. The Sheriff might like a look at it.', 'misc', 2.0, NULL, false)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight;

-- Medicine
INSERT INTO item_definitions (id, name, description, category, weight, base_price, is_stackable) VALUES
(80, 'Bandages', 'Clean cloth bandages for treating wounds.', 'misc', 0.2, 1.00, true),
(81, 'Antivenom', 'A vial of snake antivenom. Cures rattlesnake poison.', 'misc', 0.2, 5.00, true),
(82, 'Healing Tonic', 'Doc Morrison''s patent healing tonic. Restores health.', 'misc', 0.5, 3.00, true),
(83, 'Fatigue Tonic', 'An energizing tonic that fights exhaustion.', 'misc', 0.5, 2.50, true)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    weight = EXCLUDED.weight,
    base_price = EXCLUDED.base_price,
    is_stackable = EXCLUDED.is_stackable;

-- ============================================================================
-- NPC DEFINITIONS - Shopkeepers and other NPCs
-- ============================================================================

-- Shopkeepers (using JSON strings stored in TEXT columns)
INSERT INTO npc_definitions (id, name, description, npc_type, dialogue, buys_categories, sells_items) VALUES
(1, 'Mr. Henderson', 'A portly man with spectacles and a merchant''s keen eye.', 'shopkeeper',
    'Welcome to Henderson''s Mercantile! We have everything a prospector needs.',
    '["ore", "misc", "food"]',
    '[1, 2, 3, 4, 5, 6, 7, 10, 11, 20, 21, 25, 26, 30, 31, 32, 33, 34, 80]'
)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    npc_type = EXCLUDED.npc_type,
    dialogue = EXCLUDED.dialogue,
    buys_categories = EXCLUDED.buys_categories,
    sells_items = EXCLUDED.sells_items;

INSERT INTO npc_definitions (id, name, description, npc_type, dialogue, buys_categories, sells_items) VALUES
(2, 'Old Murphy', 'A weathered stable master with a gap-toothed grin.', 'shopkeeper',
    'Need a burro, stranger? Best pack animals in the territory!',
    '[]',
    '[12]'
)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    npc_type = EXCLUDED.npc_type,
    dialogue = EXCLUDED.dialogue,
    buys_categories = EXCLUDED.buys_categories,
    sells_items = EXCLUDED.sells_items;

INSERT INTO npc_definitions (id, name, description, npc_type, dialogue, buys_categories, sells_items) VALUES
(3, 'Bartender Jake', 'A mustachioed bartender polishing glasses behind the bar.', 'shopkeeper',
    'What''ll it be, stranger? Whiskey? Sarsaparilla?',
    '[]',
    '[40, 42, 43]'
)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    npc_type = EXCLUDED.npc_type,
    dialogue = EXCLUDED.dialogue,
    buys_categories = EXCLUDED.buys_categories,
    sells_items = EXCLUDED.sells_items;

INSERT INTO npc_definitions (id, name, description, npc_type, dialogue, buys_categories, sells_items) VALUES
(4, 'Doc Morrison', 'A graying man with kind eyes and steady hands.', 'shopkeeper',
    'Not feeling well? Snake bite? Mining accident? I''ve seen it all.',
    '[]',
    '[80, 81, 82, 83]'
)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    npc_type = EXCLUDED.npc_type,
    dialogue = EXCLUDED.dialogue,
    buys_categories = EXCLUDED.buys_categories,
    sells_items = EXCLUDED.sells_items;

INSERT INTO npc_definitions (id, name, description, npc_type, dialogue, buys_categories, sells_items) VALUES
(5, 'The Assayer', 'A serious man with ink-stained fingers.', 'shopkeeper',
    'Got ore to appraise? Standard fee is $2.00. Claim registration is $25.00.',
    '["ore"]',
    '[73]'
)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    npc_type = EXCLUDED.npc_type,
    dialogue = EXCLUDED.dialogue,
    buys_categories = EXCLUDED.buys_categories,
    sells_items = EXCLUDED.sells_items;

-- Non-shopkeeper NPCs
INSERT INTO npc_definitions (id, name, description, npc_type, dialogue) VALUES
(10, 'Sheriff Tom Brennan', 'A stern lawman with a star on his vest and a Colt on his hip.', 'friendly',
    'Stayin'' out of trouble, I hope? Check the wanted posters if you''re looking to earn some bounty money.'
),
(11, 'Miss Sarah Wells', 'The sharp-eyed editor of the Goldfield Gazette.', 'friendly',
    'Looking for news, stranger? Or perhaps you''ve got a story for me?'
),
(12, 'Dapper Dan', 'A well-dressed man shuffling cards with practiced ease.', 'friendly',
    'Care for a game of poker, friend? Five card draw, nothing wild.'
),
(13, 'Bank Manager', 'A thin man in a crisp suit with a hawkish gaze.', 'friendly',
    'The Bank of Goldfield is at your service. Remember, deposits over 30 days are subject to storage fees.'
),
(14, 'Red', 'A freight driver with a scar, a loud laugh and hair to match her name.', 'friendly', 'The road belongs to whoever is willing to fight for it.'),
(15, 'Slim', 'A thin man in a new hat, leaning where he can watch the door.', 'friendly', 'Never seen you before in my life, friend.'),
(16, 'Mr. Smith', 'A nervous man at the back table, with a small wooden box.', 'friendly', 'Smith. Just Smith.'),
(17, 'Zeke Tuttle', 'A sun-cured old man on an upturned bucket, talking to an empty halter. He stops when you come near, as if the halter had asked for privacy.', 'friendly', 'She''s out.')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    npc_type = EXCLUDED.npc_type,
    dialogue = EXCLUDED.dialogue;

-- ============================================================================
-- NPC PLACEMENTS - Put NPCs in their rooms
-- ============================================================================

INSERT INTO room_npcs (room_id, npc_definition_id, is_alive, current_health) VALUES
(1, 17, true, 100),  -- Zeke Tuttle in the Town Square
(2, 3, true, 100),   -- Bartender Jake in Saloon
(2, 12, true, 100),  -- Dapper Dan in Saloon
(2, 14, true, 100),  -- Red in Saloon
(2, 16, true, 100),  -- Mr. Smith in Saloon
(3, 1, true, 100),   -- Mr. Henderson in Mercantile
(4, 2, true, 100),   -- Old Murphy in Livery
(4, 15, true, 100),  -- Slim in Livery
(5, 5, true, 100),   -- Assayer in Assay Office
(6, 13, true, 100),  -- Bank Manager in Bank
(7, 10, true, 100),  -- Sheriff in Sheriff's Office
(8, 11, true, 100),  -- Sarah Wells in Gazette
(9, 4, true, 100)    -- Doc Morrison in Doctor's Office
ON CONFLICT (room_id, npc_definition_id) DO NOTHING;

-- ============================================================================
-- STARTING EQUIPMENT - Give new characters starting items
-- ============================================================================
-- (This is handled in the character creation code, not in SQL)

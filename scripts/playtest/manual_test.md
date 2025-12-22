# Manual Playtest Checklist

## Connection Test
1. `telnet localhost 4000`
2. Should see ASCII art banner
3. Should see "Enter 'new' to create..." prompt

## Account Creation Test
1. Type `new`
2. Enter username (should echo normally)
3. Enter password (should show asterisks ***)
4. Confirm password (should show asterisks ***)
5. Enter character name
6. Should see welcome message and starting room

## Login Test
1. Connect and enter existing username
2. Enter password (should show asterisks ***)
3. Should see "Welcome back" message

## Town Square Navigation Test

Starting position: Town Square

According to the description:
- NORTH: "To the north, the Saloon's swinging doors beckon"
- EAST: "The Mercantile sits to the east"
- WEST: "The Livery Stable is to the west"
- SOUTH: "A dusty road leads south toward the desert"

### Test Cases

| Command | Expected Destination | Actual | Pass/Fail |
|---------|---------------------|--------|-----------|
| `north` | The Dusty Nugget Saloon | | |
| `south` (from Saloon) | Town Square | | |
| `south` | Desert Road | | |
| `north` (from Desert) | Town Square | | |
| `east` | Henderson's Mercantile | | |
| `west` (from Mercantile) | Town Square | | |
| `west` | Murphy's Livery Stable | | |
| `east` (from Livery) | Town Square | | |

### Enter Commands Test

| Command | Expected Destination | Actual | Pass/Fail |
|---------|---------------------|--------|-----------|
| `enter saloon` | The Dusty Nugget Saloon | | |
| `exit` | Town Square | | |
| `enter mercantile` | Henderson's Mercantile | | |
| `exit` | Town Square | | |
| `enter livery` | Murphy's Livery Stable | | |
| `exit` | Town Square | | |

## Extended Navigation Test

From Mercantile:
| Command | Expected | Actual | Pass/Fail |
|---------|----------|--------|-----------|
| `north` | Territorial Assay Office | | |

From Assay Office:
| Command | Expected | Actual | Pass/Fail |
|---------|----------|--------|-----------|
| `north` | Bank of Goldfield | | |
| `south` | Henderson's Mercantile | | |

From Bank:
| Command | Expected | Actual | Pass/Fail |
|---------|----------|--------|-----------|
| `east` | Sheriff's Office | | |
| `south` | Territorial Assay Office | | |

From Sheriff's Office:
| Command | Expected | Actual | Pass/Fail |
|---------|----------|--------|-----------|
| `east` | Goldfield Gazette | | |
| `west` | Bank of Goldfield | | |

From Gazette:
| Command | Expected | Actual | Pass/Fail |
|---------|----------|--------|-----------|
| `south` | Doc Morrison's Office | | |
| `west` | Sheriff's Office | | |

From Doctor's Office:
| Command | Expected | Actual | Pass/Fail |
|---------|----------|--------|-----------|
| `north` | Goldfield Gazette | | |
| `exit` | Town Square | | |

## Other Commands Test

| Command | Expected Result | Pass/Fail |
|---------|-----------------|-----------|
| `look` | Shows current room | |
| `l` | Same as look | |
| `n` | Same as north | |
| `s` | Same as south | |
| `e` | Same as east | |
| `w` | Same as west | |
| `status` | Shows health/hunger/etc | |
| `inventory` | Shows inventory | |
| `time` | Shows game time | |
| `map` | Shows ASCII map | |
| `who` | Shows online players | |
| `help` | Shows command list | |
| `quit` | Exits game | |

## Notes

Record any issues found:

1.
2.
3.

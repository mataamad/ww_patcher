# GMDATA quest/flag dependency audit

20 town scripts scanned. Reads = IF/IFNOT queries; Writes = state-set opcodes.

## Global-flag couplings (world/story)
(world/story are GLOBAL, so a flag written in one town and read in another is a cross-town
 quest-order dependency — the usual home of ordering bugs.)

### story
  story0: written by [13, 14, 18], read by [14]  <- CROSS-TOWN
  story1: self-contained in town(s) [1]
  story2: self-contained in town(s) [2]
  story3: self-contained in town(s) [4]
  story4: self-contained in town(s) [5]
  story5: self-contained in town(s) [6]
  story6: self-contained in town(s) [7]
  story7: self-contained in town(s) [9]
  story8: self-contained in town(s) [11]
  story9: self-contained in town(s) [12]
  story10: self-contained in town(s) [14]
  story11: self-contained in town(s) [15]
  story12: self-contained in town(s) [15]
  story13: self-contained in town(s) [0]
  story14: self-contained in town(s) [5]
  story15: self-contained in town(s) [-1]
  story16: self-contained in town(s) [-1]
  story17: self-contained in town(s) [1]
  story18: self-contained in town(s) [2]
  story19: self-contained in town(s) [4]
  story20: self-contained in town(s) [8]
  story21: self-contained in town(s) [7]
  story22: self-contained in town(s) [6]
  story23: self-contained in town(s) [6]
  story24: self-contained in town(s) [9]
  story25: self-contained in town(s) [11]
  story26: self-contained in town(s) [13]
  story27: self-contained in town(s) [13]
  story28: self-contained in town(s) [13]
  story29: self-contained in town(s) [15]
  story30: self-contained in town(s) [16]
  story31: self-contained in town(s) [12]

### world
  world(0, 2): read by [-1], NO GMDATA writer -> set by exe/world event
  world(0, 5): read by [-1], NO GMDATA writer -> set by exe/world event
  world(0, 9): read by [-1, 3], NO GMDATA writer -> set by exe/world event
  world(0, 21): read by [3], NO GMDATA writer -> set by exe/world event
  world(0, 23): read by [-1], NO GMDATA writer -> set by exe/world event
  world(0, 24): read by [3], NO GMDATA writer -> set by exe/world event
  world(0, 26): read by [0], NO GMDATA writer -> set by exe/world event
  world(0, 200): read by [-1], NO GMDATA writer -> set by exe/world event
  world(0, 201): read by [1], NO GMDATA writer -> set by exe/world event
  world(0, 202): read by [2], NO GMDATA writer -> set by exe/world event
  world(1, 39): read by [-1, 3], NO GMDATA writer -> set by exe/world event
  world(1, 86): read by [2], NO GMDATA writer -> set by exe/world event
  world(2, 165): read by [7], NO GMDATA writer -> set by exe/world event
  world(3, 5): read by [4, 11], NO GMDATA writer -> set by exe/world event
  world(3, 33): read by [6], NO GMDATA writer -> set by exe/world event
  world(3, 36): read by [6, 10], NO GMDATA writer -> set by exe/world event
  world(3, 37): read by [10], NO GMDATA writer -> set by exe/world event
  world(3, 38): read by [10], NO GMDATA writer -> set by exe/world event
  world(3, 41): read by [8], NO GMDATA writer -> set by exe/world event
  world(3, 42): read by [6], NO GMDATA writer -> set by exe/world event
  world(3, 43): read by [4], NO GMDATA writer -> set by exe/world event
  world(3, 44): read by [7], NO GMDATA writer -> set by exe/world event
  world(3, 45): read by [5, 12], NO GMDATA writer -> set by exe/world event
  world(3, 202): read by [4], NO GMDATA writer -> set by exe/world event
  world(3, 203): read by [6], NO GMDATA writer -> set by exe/world event
  world(4, 200): read by [8], NO GMDATA writer -> set by exe/world event
  world(5, 44): read by [8], NO GMDATA writer -> set by exe/world event
  world(5, 67): read by [8], NO GMDATA writer -> set by exe/world event
  world(5, 69): read by [8], NO GMDATA writer -> set by exe/world event
  world(6, 55): read by [4], NO GMDATA writer -> set by exe/world event
  world(6, 60): read by [4], NO GMDATA writer -> set by exe/world event
  world(7, 5): read by [6], NO GMDATA writer -> set by exe/world event
  world(8, 200): read by [16], NO GMDATA writer -> set by exe/world event
  world(10, 200): read by [11], NO GMDATA writer -> set by exe/world event
  world(11, 25): read by [16], NO GMDATA writer -> set by exe/world event
  world(11, 32): read by [13, 17], NO GMDATA writer -> set by exe/world event
  world(11, 33): read by [13, 17], NO GMDATA writer -> set by exe/world event
  world(11, 34): read by [13, 17], NO GMDATA writer -> set by exe/world event
  world(11, 35): read by [11], NO GMDATA writer -> set by exe/world event
  world(11, 38): read by [12], NO GMDATA writer -> set by exe/world event
  world(11, 53): read by [13], NO GMDATA writer -> set by exe/world event
  world(11, 202): read by [13], NO GMDATA writer -> set by exe/world event
  world(11, 203): read by [15], NO GMDATA writer -> set by exe/world event

## Offer-gate anomalies (IF journal[X] near a journal[Y]:=1 accept, X!=Y)
  town-1(dir2) 'Sir Elgar, at your service!...': accept journal[0x17]:=1 @+0x038a gated near journal[0x18]==0@+0x31c, journal[0x18]==0@+0x34d
  town-1(dir2) 'Sir Elgar, at your service!...': accept journal[0x18]:=1 @+0x03d6 gated near journal[0x17]==0@+0x30f
  town-1(dir2) 'Sir Elgar, at your service!...': accept journal[0x3c]:=1 @+0x041d gated near journal[0x17]==0@+0x30f, journal[0x18]==0@+0x31c, journal[0x18]==0@+0x34d
  town6(dir9) 'I am Lord Barrenhawk, governor': accept journal[0x0]:=1 @+0x0303 gated near journal[0x23]==0@+0x301, journal[0x24]==0@+0x32c, journal[0x24]==0@+0x378, journal[0x42]==0@+0x398
  town6(dir9) 'I am Lord Barrenhawk, governor': accept journal[0x0]:=1 @+0x032e gated near journal[0x23]==0@+0x301, journal[0x24]==0@+0x32c, journal[0x24]==0@+0x378, journal[0x42]==0@+0x398
  town6(dir9) 'I am Lord Barrenhawk, governor': accept journal[0x0]:=1 @+0x037a gated near journal[0x23]==0@+0x301, journal[0x24]==0@+0x32c, journal[0x24]==0@+0x378, journal[0x42]==0@+0x398
  town6(dir9) 'I am Lord Barrenhawk, governor': accept journal[0x23]:=1 @+0x03ea gated near journal[0x24]==0@+0x32c, journal[0x24]==0@+0x378, journal[0x42]==0@+0x398
  town6(dir9) 'I am Lord Barrenhawk, governor': accept journal[0x24]:=1 @+0x042b gated near journal[0x42]==0@+0x398
  town6(dir9) 'I am Lord Barrenhawk, governor': accept journal[0x42]:=1 @+0x0475 gated near journal[0x24]==0@+0x378
  town13(dir16) 'Welcome to Town Hall...': accept journal[0x46]:=1 @+0x0323 gated near journal[0x45]==0@+0x2c5
  town13(dir16) 'Welcome to Town Hall...': accept journal[0x45]:=1 @+0x037c gated near journal[0x46]==0@+0x29f
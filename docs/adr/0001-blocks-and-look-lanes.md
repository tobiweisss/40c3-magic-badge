# Blocks with bound ends, and looks on lanes of their own

A timeline used to be clips with a transition stored on each clip, a separate loop transition, and looks (border, inversion) set per clip. Transitions are really pieces of animation whose first and last pictures come from their neighbours, and sequences such as text → collapse → juggle → rise → text needed pauses as glue plus special rules (which transitions leave a pile, pauses that look ahead, looks that follow other clips). We decided that a timeline is one list of **blocks**, each of whose ends is its own, from the previous block or into the next one, resolved by one resolver that reports circular bindings; the loop is simply the last block's "next" wrapping to the first. Looks live on **look lanes** above the blocks, whose segments are attached to the start or end of blocks and drawn over the finished frames, so transitions no longer blend looks; a transition may "take looks along" to keep effects like a border falling with the sand.

## Consequences

- Games, effects, collapses and rises use a **playing field** set by a margin, not by whether a border is shown; a border is drawn over whatever is underneath.
- The badge's own scrolling, blinking and marquee are no longer used: every text scrolls in frames, so long scrolling texts count against the frame budget (about 123 frames per show).
- Saved projects of the former format are not converted.
- Collapses and rises were six block types (three materials, two ways). They are now one, `grains`, with the settings `way` and `material`, because they share one simulation. Shows with the six types are no longer read (see ADR 0002).

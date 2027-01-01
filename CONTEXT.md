# Badge Studio

Badge Studio builds animations for an 11×44 LED badge: a **show** is edited as blocks and look lanes, compiled into frames, and split into badge messages for upload.

## Language

### The show

**Show**:
Everything that is uploaded: a **timeline** plus playback settings (speed, brightness, how it is split into badge messages).
_Avoid_: Project (that is the saved file around a show), animation

**Ready-made show**:
A finished show to open, or to add to one's own.
_Avoid_: Template, preset (that is a named setting of a border)

**Timeline**:
The **blocks** of a show in playing order, plus its **look lanes**. It loops: after the last block the first one follows.

**Frame**:
One 11×44 picture of the compiled show. A show has at most about 123 frames.
_Avoid_: Image, slide

### Blocks

**Block**:
One piece of the timeline that makes frames: a text, a drawing, a simulation, an effect, a pause or a transition. Every block has a **start** and an **end**.
_Avoid_: Clip (the former name), segment

**Block span**:
Where a block's frames are in the compiled show: its first frame and how many there are, with what it takes from its neighbours and whether that is a **binding problem**.
_Avoid_: Segment (that is a **look segment**)

**Start** / **End**:
The first and last picture of a block. Each is either the block's **own**, **from previous** (the end of the block before) or **into next** / **from next** (the start of the block after).

**Own**:
A start or end that the block makes by itself, e.g. the pile a sand fall leaves, or the pile a sand rise begins with.

**Binding**:
That a block's start or end comes from a neighbour. Bindings may chain over several blocks but must end at an **own** picture; a binding that goes round in a circle is a **binding problem**.

**Transition**:
A block whose start comes from the previous block and whose end leads into the next one, e.g. morph, wipe, juggle. A cut is no block at all.
_Avoid_: Connector

**Collapse** / **Rise**:
The two ways of a **sand and snow** block: the previous picture falls into a pile (start from previous, own end), or the next picture rises from a pile (own start, into next). A rise is a collapse played backwards.

**Material**:
What a picture falls apart into: fast sand, slow sand or snow. All fall by the same rules and differ only in a few settings, such as whether the grains let go one after the other, flow like water, or partly melt away.
_Avoid_: Effect, kind of collapse

**Pause**:
A block that holds the previous end or the next start for some frames.
_Avoid_: Hold (the name in the data), still

**Between blocks**:
The group of blocks that lead from one block to another: transitions and pauses. The block picker has three groups, each with one color; the other two are **content** (texts, drawings, effects, eyes, animals) and **simulations**.

**Simulation**:
A block that computes its pictures step by step from rules: Game of Life, the games that play themselves (Pong, Snake, Breakout, Tetris, Dino run), sorting, the maze, and sand and snow.
_Avoid_: Game (only some of them are games)

**Seed**:
A number or text that decides everything random in a block. The same seed and settings always give the same frames.

**Playing field**:
The area a game, effect, sand and snow, or a jumping text uses: the display minus a **margin** of 0–3 pixels. A border does not change it.

### Looks

**Look lane**:
A track above the blocks for one kind of look (border, inversion, blink). It holds **look segments** that do not overlap.
_Avoid_: Layer, effect track

**Look segment**:
A stretch of a look lane with its settings. It is shown on the whole show, on some blocks, or on some frames. Each end is attached to an **anchor**, shifted by the frames in between, so it moves along when blocks change.

**Anchor**:
The start or end of a block that an end of a look segment moves with: the nearest one, or one that the user has chosen, which then stays the anchor. The timeline shows it as a pin.
_Avoid_: Binding (that is where a block gets its pictures from)

**Look**:
What a look lane draws over the finished frames: a border around the display, inverted pixels, or blinking. A look never changes a block's pictures, unless the block **takes looks along**.

**Takes looks along**:
A setting of transitions, collapses and rises: the looks at their start and end become part of the pictures, so e.g. a border falls down with the sand.

### The badge

**Badge message**:
One of the badge's 8 slots, at most 42 frames. A show is split into badge messages that play one after another without a gap.
_Avoid_: Slot, message (alone, it is ambiguous)

### Files

**Show file**:
The one file the web app saves, imports and exports and the command line plays: a **format version**, the show, and the LED color of the preview. A show may leave settings out: a missing setting always means the same value, wherever the file is opened.
_Avoid_: Project file, save file

**Format version**:
The number of the show file's format; it belongs to the whole file, not to the show. A file without one is version 1. Older files are brought up to date step by step when they are opened, and a file of a newer version is refused.

## Example dialogue

> **Dev:** The user wants the text to fall down and then rise again as a different word. Is that four blocks?
> **Expert:** Text, collapse, juggle, rise, and the next text. The juggle starts from the pile of the collapse and ends at the start of the rise, which is the rise's own pile.
> **Dev:** And if they put a morph right after the juggle?
> **Expert:** Then the juggle would wait for the morph's start, and the morph for the juggle's end. That's a binding problem; the editor greys it out.
> **Dev:** Should the border stop while the sand falls?
> **Expert:** No, the border is a look segment on its own lane; it keeps running over the collapse. Only if the collapse takes looks along does the border fall with the sand.

## Flagged ambiguities

- "Clip" was the former name for content blocks, and transitions were stored on clips. Both are now **blocks**.
- "Message" alone may mean a **badge message** or a text; say badge message.

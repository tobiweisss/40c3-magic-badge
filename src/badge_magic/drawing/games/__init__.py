"""Games that play themselves, as blocks of a timeline: Pong, Snake, Breakout, Tetris and the dinosaur.

Pong and Snake are simulated step by step and shown every `every` steps. With "ending": "fails" the player
makes a mistake near the end of the block: in Pong a paddle misses the ball, in Snake the snake
runs into a wall or itself. Afterwards the loser blinks until the block is over. If the block is too
short for this, it gets longer. A Pong rally that goes on ("plays_on") loops without a jump: its
length is rounded to whole cycles of the rally.

The other ones always last exactly as long as asked: they are spread over the frames of the block, or planned for them.
Each declares its settings as OPTIONS, from which the editor builds its form (see settings.SIMULATION_OPTIONS).

The same seed always plays the same game.

One file per game; common.py has what they share.
"""

"""The Lighthouse — native, session-local reconstruction of ADVENTURE.

No terminal code, emulated CPU, disk access or wall clock in the turn loop.
The game uses the original room IDs. Data is shared read-only between players.
"""
import json
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORY = json.loads((HERE / 'story.json').read_text(encoding='utf8'))
ROOMS = {int(i): room for i, room in STORY['rooms'].items()}
OBJECTS = STORY['objects']
MSG = STORY['messages']
HELD, HIDDEN = 255, 254
PIER, STEPS, TOP, CHURCH, SECRET, CAVE, ALTAR, WRECK, WELL, TOWER, LOST = (
    9, 0, 8, 13, 23, 24, 25, 29, 30, 33, 34)
BELL_ACTIONS = ('PULL ROPE', 'RING BELL', 'EXAMINE BELL')
END_HINT = 'Type PLAY AGAIN to restart, or EXIT.'
HELP = ('N E S W U D   Move or climb.\n'
        'LOOK   INVENTORY   IMAGE\n'
        'EXAMINE, TAKE, DROP or USE + object.\n'
        'Try GO + place or READ + object.\n'
        'The light fades with each command.\n'
        'SPACE closes the full picture.\n'
        'EXIT returns to the BBS.')


@dataclass
class Reply:
    text: str = ''
    image: str = ''       # display full picture before the text, if set
    clear: bool = False   # start a new page instead of adding to the transcript
    leave: bool = False
    prior_image: str = ''  # last move before the light goes out


class Game:
    def __init__(self):
        self.reset()

    def reset(self):
        self.location = PIER
        self.image = ROOMS[PIER]['arrival']['image']
        self.positions = {name: obj['start'] for name, obj in OBJECTS.items()}
        self.locked = True
        self.open = False
        self.used = set()
        self.rang = False
        self.won = False
        self.turn = 0
        self.light = 30

    @property
    def room(self):
        return ROOMS[self.location]

    @property
    def ended(self):
        return self.won or self.location == LOST

    @property
    def title(self):
        return STORY['title'] if self.won else self.room['title']

    @property
    def exits(self):
        return '' if self.ended else ' '.join(self.room['exits'])

    @property
    def light_color(self):
        for threshold, color in [(30, 'WHITE'), (20, 'YELLOW'), (10, 'GREY3'),
                                 (4, 'GREY2'), (1, 'GREY1')]:
            if self.light >= threshold:
                return color
        return 'BLACK'

    def items_at(self, location):
        return [name.lower() for name, place in self.positions.items() if place == location]

    def held(self, name):
        return self.positions[name] == HELD

    def start(self):
        return Reply(ROOMS[PIER]['arrival']['description'], self.image, clear=True)

    def look(self):
        desc = self.room['description']
        if self.location == CAVE and self.held('LAMP'):
            desc = self.room['lit']
        items = self.items_at(self.location)
        if items:
            desc += '\nItems: ' + ', '.join(items)
        return Reply(desc, clear=True)

    def enter(self, location):
        self.location = location
        self.image = self.room['image']
        reply = self.look()
        reply.image = self.image
        return reply

    def win(self, action):
        self.won = True
        self.image = STORY['end']['image']
        return Reply(STORY['end'][action] + '\n\n' + END_HINT, self.image, clear=True)

    def play(self, line):
        command = ' '.join(line.upper().split())
        if command in ('EXIT', 'QUIT'):
            return Reply(leave=True)
        if command in ('?', 'HELP'):
            return Reply(END_HINT if self.ended else HELP)
        if not command:
            return Reply()
        if self.ended:
            if command == 'IMAGE':
                return Reply(image=self.image)
            if command != 'PLAY AGAIN':
                return Reply(END_HINT)
            self.reset()
            reply = self.start()
        else:
            reply = self.execute(command)
        if not self.ended:
            # $7FDF: the original checks for zero *before* decrementing.
            # Using oil or solving the last puzzle at zero is still possible.
            self.turn += 1
            if self.light == 0:
                ending = self.enter(LOST)
                ending.prior_image = reply.image
                return ending
            self.light -= 1
            events = []
            if self.light in (29, 19, 9, 3):
                events.append(MSG['fading'])
            if self.turn in (20, 40, 60):
                events.append(MSG['turn' + str(self.turn)])
            reply.text = '\n'.join(filter(None, [reply.text] + events))
        return reply

    def execute(self, cmd):
        if cmd == 'IMAGE':
            return Reply(image=self.image)
        if cmd == 'LOOK':
            return self.look()
        if cmd == 'INVENTORY':
            inventory = self.items_at(HELD)
            names = '\n'.join('  - ' + item for item in inventory)
            return Reply(MSG['carrying'] + '\n' + (names or MSG['empty']))
        if cmd in ('N', 'E', 'S', 'W', 'U', 'D'):
            dest = self.room['exits'].get(cmd)
            return self.enter(dest) if dest is not None else Reply(MSG['blocked'])
        if cmd in ('UNLOCK DOOR', 'OPEN DOOR', 'GO DOOR'):
            return self.door(cmd)
        if cmd == 'GO PASSAGE':
            if not self.held('LAMP'):
                return Reply(MSG['dark'])
            if self.location not in (SECRET, CAVE):
                return Reply(MSG['no_passage'])
            return self.enter(SECRET if self.location == CAVE else CAVE)
        if cmd in STORY['go']:
            action = STORY['go'][cmd]
            dest = action['routes'].get(str(self.location))
            return self.enter(dest) if dest is not None else Reply(action['failure'])
        if cmd == 'READ LOG':
            return Reply(MSG['read' if self.held('LOG') else 'no_log'])
        if cmd in BELL_ACTIONS:
            if self.location == CHURCH:
                return Reply(self.room['examine']['BELL'])
            if self.location == TOWER:
                self.rang = True
                if 'CRYSTAL' in self.used:
                    return self.win('bell')
                return Reply(MSG['bell'])
        verb, _, noun = cmd.partition(' ')
        if verb == 'EXAMINE' and noun:
            return Reply(self.examine(noun))
        if cmd not in STORY['commands']:
            return Reply(MSG['unknown'])
        if verb in ('TAKE', 'DROP'):
            if noun not in OBJECTS:
                return Reply(MSG['impossible'])
            obj = OBJECTS[noun]
            if verb == 'TAKE':
                if self.positions[noun] != self.location:
                    return Reply(obj['absent'])
                self.positions[noun] = HELD
                return Reply(obj['take'])
            if not self.held(noun):
                return Reply(obj['missing'])
            self.positions[noun] = self.location
            return Reply(obj['drop'])
        if verb == 'USE':
            return self.use(noun)
        return Reply(MSG['unknown'])

    def door(self, cmd):
        if self.location not in (4, 5):
            return Reply(MSG['no_door'])
        if cmd == 'UNLOCK DOOR':
            if not self.held('KEY'):
                return Reply(MSG['no_key'])
            self.locked = False
            return Reply(MSG['unlock'])
        if cmd == 'OPEN DOOR':
            if self.locked:
                return Reply(MSG['locked'])
            self.open = True
            return Reply(MSG['open'])
        if not self.open:
            return Reply(MSG['closed'])
        return self.enter(5 if self.location == 4 else 4)

    def use(self, name):
        rule = OBJECTS[name]['use']
        if self.location != rule['room']:
            return Reply(rule['wrong'])
        if not self.held(name):
            return Reply(rule['need'])
        if name == 'CRYSTAL' and self.rang:
            return self.win('crystal')
        if name == 'OIL':
            self.light = 100
            self.positions[name] = HIDDEN
        if rule['reveal']:
            if name in self.used:
                return Reply(rule['repeat'])
            self.positions[rule['reveal']] = self.location
        self.used.add(name)
        return Reply(rule['success'])

    def examine(self, name):
        if name in OBJECTS:
            if self.held(name):
                return OBJECTS[name]['examine']
            if name != 'HANDLE':
                return OBJECTS[name]['missing']
        if name == 'LIGHT':
            if self.location != TOP:
                return MSG['no_light']
            return MSG['sputter' if self.light < 4 else 'steady']
        detail = self.room['examine'].get(name, MSG['unseen'])
        if self.location == WRECK and name == 'BOAT':
            if 'OIL' not in self.used and self.positions['OIL'] == HIDDEN:
                self.positions['OIL'] = WRECK
                return detail + '\n' + MSG['oil_found']
        if self.location == WELL:
            if name == 'WELL' and 'HANDLE' in self.used:
                return MSG['well_raised']
            if name == 'BUCKET' and self.positions['MEDALLION'] == WELL:
                return MSG['bucket_full']
        if self.location == ALTAR and name == 'ALTAR' and 'MEDALLION' in self.used:
            return MSG['altar_open']
        if self.location == SECRET and name in ('ROCKS', 'FLOOR', 'MARKINGS') and 'HAMMER' in self.used:
            return MSG[name.lower() + '_broken']
        return detail

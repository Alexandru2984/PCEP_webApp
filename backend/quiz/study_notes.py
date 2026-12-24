"""Public study notes and worked questions, one entry per syllabus objective.

These are published with their answers on the static /practice/ pages, so they
are written separately from the question bank: bank answers stay private until a
learner submits one. ``test_study_notes`` runs every snippet, compares the real
output with ``answer`` and rejects a near copy of a bank snippet.

``answer`` is the exact output. When a program stops with an exception, its last
line is the exception name. ``stdin`` holds what the user types, if anything.
Backticks mark inline code.
"""

from __future__ import annotations


# Change this date when the text below changes; the sitemap reports it.
STUDY_NOTES_UPDATED = '2026-12-25'


def _example(question, code, answer, explanation, stdin=''):
    return {
        'question': question,
        'code': code.strip('\n'),
        'answer': answer,
        'explanation': explanation,
        'stdin': stdin,
    }


STUDY_NOTES = {
    '1.1': {
        'slug': 'interpreter-compiler-syntax-semantics',
        'title': 'Interpreter, compiler, syntax and semantics',
        'intro': 'How Python turns a source file into a running program, and the words '
                 'the exam uses for the parts of a language.',
        'points': (
            'A compiler translates the whole source before the program runs. An '
            'interpreter reads the program and executes it directly.',
            'The standard Python implementation does both: it compiles source to '
            'bytecode, then its virtual machine interprets the bytecode.',
            'Lexis is the set of words a language accepts, syntax is how they may be '
            'arranged, and semantics is what a correct arrangement means.',
            'A syntax error is found before the first line runs. An exception appears '
            'only when the faulty line is reached. A semantic error raises nothing and '
            'gives a wrong result.',
        ),
        'examples': (
            _example(
                'The closing parenthesis on line 2 is missing. What is the result?',
                "print('start')\nprint('end'",
                'SyntaxError',
                'Python parses the whole file first. The file is not valid, so nothing '
                'runs and `start` is never printed.',
            ),
            _example(
                'Line 2 uses a name that was never created. What is the result?',
                "print('start')\nprint(finish)",
                'start\nNameError',
                'The syntax is correct, so execution begins. The first line prints, and '
                'the exception is raised when line 2 is reached.',
            ),
            _example(
                'This should print the average of 4 and 8. What does it print?',
                'average = 4 + 8 / 2\nprint(average)',
                '8.0',
                'Division runs before addition, so the program adds 4 and 4.0. The code '
                'is valid and raises nothing, but the result is wrong: a semantic error. '
                'The fix is `(4 + 8) / 2`.',
            ),
            _example(
                'Is Python compiled or interpreted?',
                '',
                'Both, in the standard implementation (CPython).',
                'Source is compiled to bytecode, which is then interpreted by the Python '
                'virtual machine. It is called an interpreted language because you run '
                'the source directly, without a separate build step.',
            ),
        ),
    },
    '1.2': {
        'slug': 'keywords-indentation-comments',
        'title': 'Keywords, indentation and comments',
        'intro': 'The rules that give a Python program its shape: reserved words, one '
                 'instruction per line, blocks made of indentation, and comments.',
        'points': (
            'Keywords such as `if`, `for`, `None` and `True` are reserved and cannot be '
            'used as names. They are case-sensitive.',
            'Indentation defines a block. Every line of a block needs the same '
            'indentation; PEP 8 recommends four spaces.',
            'A comment starts at `#` and ends with the line. A `#` inside a string is '
            'ordinary text.',
            'An instruction ends with its line, unless a bracket is still open or the '
            'line ends with a backslash.',
        ),
        'examples': (
            _example(
                'Which letters are printed?',
                """
score = 3
if score > 5:
    print('A')
    print('B')
print('C')
""",
                'C',
                'Both indented lines belong to the `if` block, which is skipped because '
                '`3 > 5` is false. The last line is outside the block and always runs.',
            ),
            _example(
                'Which lines produce output?',
                """
# print('one')
print('two')  # print('three')
print('# four')
""",
                'two\n# four',
                'Everything after `#` is ignored, except on the last line, where the '
                'character is inside quotes and is part of the string.',
            ),
            _example(
                'The instruction is split over two lines. What is printed?',
                'total = 1 + 2 + \\\n    3\nprint(total)',
                '6',
                'The backslash joins the two lines into one instruction, so the '
                'indentation of the second line does not start a block.',
            ),
            _example(
                'What happens when a keyword is used as a variable name?',
                "None = 'empty'\nprint(None)",
                'SyntaxError',
                '`None` is a keyword, so assigning to it is refused before the program '
                'starts. A lowercase `none` would be a normal name.',
            ),
        ),
    },
    '1.3': {
        'slug': 'literals-variables-numeral-systems',
        'title': 'Literals, variables and numeral systems',
        'intro': 'Writing integers, floats, strings and Booleans directly in code, using '
                 'binary, octal and hexadecimal numbers, and naming variables.',
        'points': (
            '`0b`, `0o` and `0x` start binary, octal and hexadecimal integers. They are '
            'only a notation: `print()` shows the value in decimal.',
            '`3e2` means 3 × 10². Scientific notation always creates a float.',
            'Underscores may separate digits, so `1_000` equals `1000`.',
            'A name contains letters, digits and underscores, does not start with a digit '
            'and is case-sensitive. PEP 8 recommends `lower_case_with_underscores`.',
        ),
        'examples': (
            _example(
                'What are these numbers in decimal?',
                'print(0o20, 0b1100 - 0xA)',
                '16 2',
                '`0o20` is two eights. `0b1100` is 8 + 4 = 12 and `0xA` is 10, so the '
                'difference is 2.',
            ),
            _example(
                'What does this print?',
                'print(25e-1, 4e2, 1_500)',
                '2.5 400.0 1500',
                'Numbers written with `e` are floats, even when the value is whole, so '
                '`4e2` prints as `400.0`. The underscore does not change the integer.',
            ),
            _example(
                'What does this print?',
                "city = 'Oslo'\nCity = 'Rome'\nprint(city)",
                'Oslo',
                'Names are case-sensitive, so `city` and `City` are two variables.',
            ),
            _example(
                'What does this print?',
                'width = 5\nheight = width\nwidth = width + 2\nprint(width, height)',
                '7 5',
                '`height = width` gives `height` the current value. Assigning a new value '
                'to `width` later does not affect `height`.',
            ),
        ),
    },
    '1.4': {
        'slug': 'operators-and-data-types',
        'title': 'Operators, priorities and data types',
        'intro': 'Arithmetic, bitwise, relational and logical operators, the order in '
                 'which they run, and how values change type.',
        'points': (
            '`/` always returns a float. `//` rounds down, toward negative infinity, and '
            '`%` takes the sign of the divisor.',
            'Priority from high to low: `**`, unary minus, `*` `/` `//` `%`, `+` `-`, '
            'shifts, `&`, `^`, `|`, comparisons, `not`, `and`, `or`.',
            '`**` groups from right to left; the other arithmetic operators group from '
            'left to right.',
            'Floats are approximate, so compare them after rounding, not with `==`.',
            '`int()` cuts off the fraction, while `round()` goes to the nearest value.',
        ),
        'examples': (
            _example(
                'What does floor division do with a negative number?',
                'print(-17 // 5, -17 % 5)',
                '-4 3',
                'The exact quotient is -3.4, which rounds down to -4. The remainder makes '
                'the two agree: `-4 * 5 + 3` is -17.',
            ),
            _example(
                'In which order do these operators run?',
                'print(3 ** 2 ** 2, -4 ** 2)',
                '81 -16',
                '`**` groups from the right, so the first value is `3 ** 4`. It also runs '
                'before unary minus, so the second value is `-(4 ** 2)`.',
            ),
            _example(
                'What do the bitwise operators return?',
                'print(9 & 5, 9 | 5)\nprint(9 ^ 5, 5 << 3)',
                '1 13\n12 40',
                '9 is `1001` and 5 is `0101`. `&` keeps bits set in both, `|` bits set in '
                'either, `^` bits that differ. Shifting left by 3 multiplies by 8.',
            ),
            _example(
                'Are these comparisons true?',
                'print(0.1 * 3 == 0.3, round(0.1 * 3, 5) == 0.3)',
                'False True',
                '0.1 has no exact binary form, so `0.1 * 3` is slightly more than 0.3. '
                'Rounding both to the same precision removes the difference.',
            ),
            _example(
                'What does this print?',
                "print(int(7.9), int('7') + 0.5, str(7) + '9')",
                '7 7.5 79',
                '`int()` cuts the fraction, an integer plus a float gives a float, and '
                '`+` between two strings joins them.',
            ),
        ),
    },
    '1.5': {
        'slug': 'input-and-print',
        'title': 'Console input and output',
        'intro': 'Reading text with input(), converting it to numbers, and controlling '
                 'what print() puts between and after its arguments.',
        'points': (
            '`input()` always returns a string, even when the user types digits.',
            'Convert with `int()` or `float()` before doing arithmetic. Text that is not '
            'a valid number raises `ValueError`.',
            '`sep` is placed between the arguments of `print()` and is a space by default.',
            '`end` is printed after the last argument and is a new line by default.',
        ),
        'examples': (
            _example(
                'What does this print?',
                "print('2026', '12', '25', sep='-', end='!')\nprint('done')",
                '2026-12-25!done',
                '`sep` replaces the spaces between the values. `end` replaces the new '
                'line, so the second call continues on the same line.',
            ),
            _example(
                'The user types 4. What is printed?',
                'amount = input()\nprint(amount * 3)',
                '444',
                "`amount` is the string `'4'`, and multiplying a string repeats it. With "
                '`int(input())` the result would be 12.',
                stdin='4\n',
            ),
            _example(
                'The user types 3, then 5. What is printed?',
                'first = int(input())\nsecond = float(input())\nprint(first + second)',
                '8.0',
                'Adding an integer to a float gives a float, so the result keeps its '
                'decimal point.',
                stdin='3\n5\n',
            ),
            _example(
                'The user types 2.5. What is the result?',
                'size = int(input())\nprint(size)',
                'ValueError',
                '`int()` does not accept a string with a decimal point. '
                '`int(float(input()))` would work and give 2.',
                stdin='2.5\n',
            ),
        ),
    },
    '2.1': {
        'slug': 'if-elif-else',
        'title': 'Decisions with if, elif and else',
        'intro': 'Choosing which instructions run: single and multiple conditions, '
                 'nested decisions, and which else belongs to which if.',
        'points': (
            'In an `if`-`elif`-`else` chain at most one branch runs: the first whose '
            'condition is true.',
            'Separate `if` instructions are independent, so several of them can run.',
            'An `else` belongs to the `if` with the same indentation.',
            'Zero, `None` and empty strings, lists, tuples and dictionaries count as '
            'false in a condition.',
        ),
        'examples': (
            _example(
                'Two conditions are true. What is printed?',
                """
temperature = 18
if temperature > 15:
    print('mild')
elif temperature > 10:
    print('cool')
else:
    print('cold')
""",
                'mild',
                '18 is also greater than 10, but the chain stops at the first true '
                'condition, so the `elif` is never checked.',
            ),
            _example(
                'What does this print?',
                """
number = 12
if number % 2 == 0:
    print('even')
if number % 3 == 0:
    print('multiple of three')
else:
    print('something else')
""",
                'even\nmultiple of three',
                'These are two separate decisions. The `else` belongs only to the second '
                '`if`, whose condition is true.',
            ),
            _example(
                'Which if does the else belong to?',
                """
a = 4
b = 9
if a > 5:
    if b > 5:
        print('both large')
else:
    print('a is small')
""",
                'a is small',
                'The `else` is aligned with the outer `if`. That condition is false, so '
                'the inner decision is skipped entirely.',
            ),
            _example(
                'What does this print?',
                """
basket = []
if basket:
    print('ready to pay')
else:
    print('nothing to buy')
""",
                'nothing to buy',
                'An empty list counts as false. This is the usual way to test whether a '
                'collection contains anything.',
            ),
        ),
    },
    '2.2': {
        'slug': 'loops-range-break-continue',
        'title': 'Loops with for, while, range(), break and continue',
        'intro': 'Repeating instructions, stopping early, skipping a step, and the else '
                 'branch that surprises most learners.',
        'points': (
            '`range(start, stop, step)` never includes `stop`. The step can be negative.',
            '`break` leaves the loop. `continue` skips to the next iteration.',
            'The `else` of a loop runs when the loop ends without `break`.',
            '`break` and `continue` affect only the innermost loop.',
            '`pass` does nothing; it fills a block that must not be empty.',
        ),
        'examples': (
            _example(
                'Which numbers are printed?',
                "for number in range(10, 0, -3):\n    print(number, end=' ')",
                '10 7 4 1',
                'The loop counts down by 3 and stops before reaching 0.',
            ),
            _example(
                'When does the else branch of a loop run?',
                """
for number in [3, 8, 5]:
    if number > 10:
        print('found')
        break
else:
    print('not found')
""",
                'not found',
                'No number is greater than 10, so `break` never runs. The loop ends '
                'normally and its `else` runs.',
            ),
            _example(
                'What are the final values?',
                """
number = 0
total = 0
while number < 6:
    number += 1
    if number % 2 == 0:
        continue
    total += number
print(number, total)
""",
                '6 9',
                '`continue` skips the addition for 2, 4 and 6, so the total is 1 + 3 + 5. '
                'The increment comes first; after `continue` it would never end.',
            ),
            _example(
                'How many times does the inner instruction run?',
                """
count = 0
for row in range(4):
    for column in range(row):
        count += 1
print(count)
""",
                '6',
                'The inner loop runs 0, 1, 2 and then 3 times. `range(0)` is empty, so '
                'the first row adds nothing.',
            ),
        ),
    },
    '3.1': {
        'slug': 'lists',
        'title': 'Lists: indexing, slicing, methods and copies',
        'intro': 'Building and changing lists, taking slices, writing comprehensions, and '
                 'the difference between copying a list and naming it twice.',
        'points': (
            'Indexes start at 0, and -1 is the last element. A slice leaves out its end '
            'index and never raises `IndexError`.',
            '`append()`, `insert()` and `sort()` change the list and return `None`. '
            '`sorted()` returns a new list.',
            '`b = a` creates a second name for the same list. `a[:]` creates a copy.',
            'A slice copy is shallow: inner lists are still shared.',
            '`del items[i]` removes by position; `x in items` tests for a value.',
        ),
        'examples': (
            _example(
                'What do these two slices return?',
                "letters = ['p', 'q', 'r', 's', 't']\nprint(letters[1:4], letters[::-2])",
                "['q', 'r', 's'] ['t', 'r', 'p']",
                'The first slice covers indexes 1 to 3. The second starts at the end and '
                'moves back two positions at a time.',
            ),
            _example(
                'What does sort() return?',
                'marks = [40, 10, 30]\nresult = marks.sort()\nprint(result, marks)',
                'None [10, 30, 40]',
                '`sort()` changes the list in place and returns `None`. To keep the '
                'original order, use `sorted(marks)`.',
            ),
            _example(
                'Only one element is changed. What is printed?',
                'row = [1, 2]\ngrid = [row, row]\ngrid[0].append(5)\nprint(grid)',
                '[[1, 2, 5], [1, 2, 5]]',
                'Both elements refer to the same inner list. Use `[row[:], row[:]]` to '
                'store two separate copies.',
            ),
            _example(
                'What does this print?',
                """
queue = [5, 6, 7, 8]
del queue[1]
queue.insert(1, 9)
print(queue, queue.index(7))
""",
                '[5, 9, 7, 8] 2',
                '`del` removes the 6, and `insert(1, 9)` puts 9 before index 1. The value '
                '7 is then at index 2.',
            ),
            _example(
                'What does this comprehension build?',
                'print([number * 10 for number in range(6) if number % 2])',
                '[10, 30, 50]',
                'The condition keeps odd numbers, because a remainder of 1 counts as true. '
                'Each one is then multiplied by 10.',
            ),
        ),
    },
    '3.2': {
        'slug': 'tuples',
        'title': 'Tuples and immutability',
        'intro': 'Creating, indexing and unpacking tuples, and what immutable really '
                 'means when a tuple contains a list.',
        'points': (
            'The comma makes the tuple, not the parentheses. A tuple with one element is '
            'written `(5,)`.',
            'Indexing and slicing work as for lists, and a slice of a tuple is a tuple.',
            'Assigning to an element raises `TypeError`. There is no `append()`.',
            'A list stored inside a tuple can still be changed.',
        ),
        'examples': (
            _example(
                'Which of these is a tuple?',
                'first = (8)\nsecond = (8,)\nprint(type(first).__name__, type(second).__name__)',
                'int tuple',
                'Parentheses alone only group an expression. The trailing comma creates '
                'the tuple.',
            ),
            _example(
                'The tuple is immutable. Does this fail?',
                "record = ('Ada', [90, 85])\nrecord[1].append(70)\nprint(record)",
                "('Ada', [90, 85, 70])",
                'The tuple still holds the same two objects. The list is mutable, so its '
                'content can change.',
            ),
            _example(
                'What is the result?',
                'size = (640, 480)\nsize[0] = 800\nprint(size)',
                'TypeError',
                'A tuple does not support item assignment. Build a new one instead: '
                '`size = (800, size[1])`.',
            ),
            _example(
                'What does this print?',
                """
point = 3, 4
x, y = point
x, y = y, x
print(x, y, point)
""",
                '4 3 (3, 4)',
                'The tuple is unpacked into two variables, which are then swapped. The '
                'tuple itself does not change.',
            ),
        ),
    },
    '3.3': {
        'slug': 'dictionaries',
        'title': 'Dictionaries: keys, values and iteration',
        'intro': 'Storing values under keys, adding and removing pairs, checking for a '
                 'key, and looping with keys(), values() and items().',
        'points': (
            'Assigning to a new key adds a pair; assigning to an existing key replaces '
            'its value.',
            '`in` searches the keys, not the values.',
            '`d[key]` raises `KeyError` when the key is missing. `d.get(key)` returns '
            '`None` or the default you give.',
            'Looping over a dictionary gives its keys, in insertion order. `items()` gives '
            'pairs.',
            'Keys must be immutable values, such as strings, numbers or tuples of them.',
        ),
        'examples': (
            _example(
                'What does the dictionary contain at the end?',
                "stock = {'pen': 3}\nstock['ink'] = 1\nstock['pen'] += 2\nprint(stock)",
                "{'pen': 5, 'ink': 1}",
                'The new key is added after the existing one. Updating a key keeps its '
                'position.',
            ),
            _example(
                'What does the in operator search?',
                "ages = {'Ana': 30, 'Bo': 25}\nprint(25 in ages, 'Bo' in ages)",
                'False True',
                '`in` checks keys. To search the values, use `25 in ages.values()`.',
            ),
            _example(
                'What happens when the key is missing?',
                """
ages = {'Ana': 30}
print(ages.get('Cy'), ages.get('Cy', 0))
print(ages['Cy'])
""",
                'None 0\nKeyError',
                '`get()` returns `None`, or the default when one is given. Square brackets '
                'raise an exception.',
            ),
            _example(
                'What does this print?',
                """
prices = {'tea': 2, 'cake': 4}
del prices['tea']
prices['juice'] = 3
for name, price in prices.items():
    print(name, price * 2)
""",
                'cake 8\njuice 6',
                '`items()` gives one key and value pair at a time, which the loop unpacks '
                'into two names.',
            ),
        ),
    },
    '3.4': {
        'slug': 'strings',
        'title': 'Strings: slicing, escapes and methods',
        'intro': 'Reading parts of a string, writing quotes and special characters, and '
                 'using methods that return a new string.',
        'points': (
            'Strings are immutable. Methods such as `upper()`, `replace()` and `strip()` '
            'return a new string.',
            'An escape such as `\\n` or `\\t` is written with two characters but counts as '
            'one.',
            'Triple quotes allow a string to continue over several lines.',
            '`find()` returns -1 when the text is missing, while `index()` raises '
            '`ValueError`.',
        ),
        'examples': (
            _example(
                'Which parts of the word are printed?',
                "word = 'notebook'\nprint(word[4:], word[-4:-1], word[::-1][0])",
                'book boo k',
                'The first slice runs from index 4 to the end. The second stops before the '
                'last letter. The third reverses the word and takes its first letter.',
            ),
            _example(
                'Does the method change the string?',
                "name = 'ada'\nname.upper()\nprint(name, name.upper())",
                'ada ADA',
                'The second line creates a new string and discards it. To keep the result, '
                'write `name = name.upper()`.',
            ),
            _example(
                'How many characters does the string have?',
                "print(len('it\\'s\\tok\\n'))",
                '8',
                "The characters are `i`, `t`, an apostrophe, `s`, a tab, `o`, `k` and a new "
                'line. Each escape counts as one.',
            ),
            _example(
                'What is the result?',
                "code = 'A17'\ncode[0] = 'B'\nprint(code)",
                'TypeError',
                "Strings do not support item assignment. Build a new one: `'B' + code[1:]`.",
            ),
            _example(
                'What does this print?',
                "print('4,8,,15'.split(','), '+'.join(['a', 'b', 'c']))",
                "['4', '8', '', '15'] a+b+c",
                'Two commas in a row leave an empty string between them. `join()` is '
                'called on the separator and receives the list.',
            ),
        ),
    },
    '4.1': {
        'slug': 'functions-return-recursion',
        'title': 'Functions, return values and recursion',
        'intro': 'Defining and calling functions, what they return when nothing is '
                 'returned, functions that call themselves, and simple generators.',
        'points': (
            '`return` ends the function immediately and sends back a value.',
            'A function that ends without `return`, or with an empty one, returns `None`.',
            'Printing a value is not the same as returning it.',
            'A recursive function needs a condition that stops the calls; without it '
            'Python raises `RecursionError`.',
            '`yield` makes the function a generator, which produces values one at a time.',
        ),
        'examples': (
            _example(
                'What is printed, and in which order?',
                """
def area(width, height):
    print(width * height)

result = area(3, 4)
print(result)
""",
                '12\nNone',
                'The function prints 12 but returns nothing, so `result` is `None`.',
            ),
            _example(
                'What does this function calculate?',
                """
def digits(number):
    if number < 10:
        return 1
    return 1 + digits(number // 10)

print(digits(4096))
""",
                '4',
                'Each call removes the last digit and adds 1. The calls stop at a number '
                'below 10, so the result is the number of digits.',
            ),
            _example(
                'What does this print?',
                """
def countdown(number):
    while number > 0:
        yield number
        number -= 1

print(list(countdown(3)))
""",
                '[3, 2, 1]',
                'The function pauses at each `yield`. `list()` asks for values until the '
                'generator ends.',
            ),
            _example(
                'When does each call end?',
                """
def check(number):
    if number < 0:
        return 'negative'
    print('checking')
    return 'fine'

print(check(-1))
print(check(1))
""",
                'negative\nchecking\nfine',
                'The first call returns inside the `if`, so it never reaches `print()`. '
                'The second one runs to the last line.',
            ),
        ),
    },
    '4.2': {
        'slug': 'function-arguments-and-scope',
        'title': 'Function arguments and variable scope',
        'intro': 'Positional, keyword and default arguments, and which variable a name '
                 'refers to inside a function.',
        'points': (
            'Positional arguments come first in a call, then keyword arguments.',
            'Parameters with default values come after those without.',
            'Assigning to a name inside a function makes it local, unless it is declared '
            '`global`.',
            'A function can read a global variable without declaring it.',
            'Changing a list received as an argument changes the caller’s list. Assigning '
            'a new value to the parameter does not.',
        ),
        'examples': (
            _example(
                'Which values reach the function?',
                """
def show(first, second=2, third=3):
    print(first, second, third)

show(1, third=9)
""",
                '1 2 9',
                'The first value is positional, `third` is given by name, and `second` '
                'keeps its default.',
            ),
            _example(
                'Does the function change the global variable?',
                """
level = 1

def raise_level():
    level = 5
    return level

print(raise_level(), level)
""",
                '5 1',
                'The assignment creates a local `level` that hides the global one. The '
                'global variable keeps its value.',
            ),
            _example(
                'What is the result?',
                """
visits = 0

def visit():
    visits += 1

visit()
print(visits)
""",
                'UnboundLocalError',
                '`visits += 1` assigns, so the name is local, and it has no value yet when '
                'it is read. Adding `global visits` to the function fixes it.',
            ),
            _example(
                'Which of the two arguments changes outside the function?',
                """
def update(values, extra):
    values.append(extra)
    extra = 100

data = [1]
number = 2
update(data, number)
print(data, number)
""",
                '[1, 2] 2',
                '`append()` changes the list that both names refer to. `extra = 100` only '
                'gives the local name a new value.',
            ),
        ),
    },
    '4.3': {
        'slug': 'exception-hierarchy',
        'title': 'The built-in exception hierarchy',
        'intro': 'How Python groups its built-in exceptions, and why a handler for a '
                 'general exception also catches the specific ones.',
        'points': (
            '`BaseException` is the root. `Exception`, `SystemExit` and '
            '`KeyboardInterrupt` are directly below it.',
            '`LookupError` covers `IndexError` and `KeyError`.',
            '`ArithmeticError` covers `ZeroDivisionError` and `OverflowError`.',
            '`TypeError` means the wrong type of value. `ValueError` means the right type '
            'with an unsuitable value.',
            'An `except` branch catches the named exception and everything below it.',
        ),
        'examples': (
            _example(
                'Which of these relations are true?',
                'print(issubclass(KeyError, LookupError), issubclass(IndexError, KeyError))',
                'True False',
                '`KeyError` and `IndexError` are both children of `LookupError`. Neither '
                'one contains the other.',
            ),
            _example(
                'Does except Exception catch Ctrl+C?',
                'print(issubclass(KeyboardInterrupt, Exception))\n'
                'print(issubclass(KeyboardInterrupt, BaseException))',
                'False\nTrue',
                '`KeyboardInterrupt` is outside `Exception`, so a general handler does not '
                'stop the user from interrupting the program.',
            ),
            _example(
                'Which exception does each value cause?',
                """
for value in ('ten', None):
    try:
        int(value)
    except ValueError:
        print('ValueError')
    except TypeError:
        print('TypeError')
""",
                'ValueError\nTypeError',
                'A string is an accepted type, but this one is not a number. `None` is not '
                'an accepted type at all.',
            ),
            _example(
                'Which exception is caught here?',
                """
try:
    print({'a': 1}['b'])
except LookupError as error:
    print(type(error).__name__)
""",
                'KeyError',
                'The handler names the parent class, but the exception keeps its own type.',
            ),
        ),
    },
    '4.4': {
        'slug': 'try-except',
        'title': 'Handling exceptions with try and except',
        'intro': 'Which lines run after an error, how Python chooses the except branch, '
                 'and what happens when a function does not handle its own exception.',
        'points': (
            'When a line in `try` raises, the rest of the block is skipped.',
            'Branches are checked from top to bottom, and only the first match runs. Put '
            'specific exceptions before general ones.',
            'An exception that nobody handles leaves the function and continues to its '
            'caller.',
            'After a handled exception the program continues below the whole `try` '
            'instruction.',
        ),
        'examples': (
            _example(
                'Which words are printed?',
                """
try:
    print('one')
    int('two')
    print('three')
except ValueError:
    print('four')
print('five')
""",
                'one\nfour\nfive',
                'The conversion fails, so `three` is skipped. The handler runs, then the '
                'program continues after the `try` instruction.',
            ),
            _example(
                'Two branches match. Which one runs?',
                """
ages = {'Ana': 30}
try:
    print(ages['Bo'])
except LookupError:
    print('nothing found')
except KeyError:
    print('no such key')
""",
                'nothing found',
                '`KeyError` is a kind of `LookupError`, so the first branch matches and '
                'the second can never run. The specific one should come first.',
            ),
            _example(
                'Where is the exception handled?',
                """
def inner():
    return [1, 2][5]

def outer():
    inner()
    print('after inner')

try:
    outer()
except IndexError:
    print('handled outside')
""",
                'handled outside',
                'Neither function handles the exception, so both end early and it reaches '
                'the `try` around the call.',
            ),
            _example(
                'What is the result?',
                """
try:
    total = '5' + 5
except ValueError:
    print('bad value')
print('finished')
""",
                'TypeError',
                'Adding a string and an integer raises `TypeError`, which does not match '
                'the handler. The program stops and `finished` is not printed.',
            ),
        ),
    },
}


def public_topics():
    """Return the notes in syllabus order, ready for the static-page generator."""
    from .syllabus import OBJECTIVE_LABELS, OBJECTIVE_MODULE

    return [
        {
            **STUDY_NOTES[objective],
            'objective': objective,
            'module': OBJECTIVE_MODULE[objective],
            'updated': STUDY_NOTES_UPDATED,
        }
        for objective in OBJECTIVE_LABELS
    ]

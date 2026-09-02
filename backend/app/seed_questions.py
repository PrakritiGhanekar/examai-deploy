"""
Seed the question bank for ExamAI's four core subjects.

Run it once the schema is up to date:

    alembic upgrade head
    python -m app.seed_questions

Idempotent by subject: a subject that already has at least one question in the
bank is skipped untouched, so a second run inserts nothing and adding a fifth
subject later only inserts that one.

Each subject carries 30 questions - 18 mcq, 7 short_answer, 5 long_answer -
deliberately more than the 20 an exam draws, so two students sitting the same
randomised exam are not handed identical papers. Every short_answer and
long_answer has a model_answer: the Weeks 3-4 AI marking has nothing to grade
against without one.
"""

from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import Difficulty, Option, Question, QuestionType, Role, User

# Short aliases keep the question tables below readable.
EASY = Difficulty.easy
MED = Difficulty.medium
HARD = Difficulty.hard

# MCQs are worth one mark; subjective answers are worth more because they take
# longer to write and are marked against a rubric rather than a key.
MCQ_MARKS = 1.0
SHORT_MARKS = 4.0
LONG_MARKS = 9.0


def mcq(topic: str, difficulty: Difficulty, prompt: str, options: List[str], correct: int) -> dict:
    """Single-correct-answer question. `correct` indexes into `options`."""
    return {
        "topic": topic,
        "question_type": QuestionType.mcq,
        "difficulty": difficulty,
        "prompt": prompt,
        "max_marks": MCQ_MARKS,
        "options": [{"text": text, "is_correct": i == correct} for i, text in enumerate(options)],
    }


def short(topic: str, difficulty: Difficulty, prompt: str, model_answer: str) -> dict:
    return {
        "topic": topic,
        "question_type": QuestionType.short_answer,
        "difficulty": difficulty,
        "prompt": prompt,
        "max_marks": SHORT_MARKS,
        "model_answer": model_answer,
    }


def essay(topic: str, difficulty: Difficulty, prompt: str, model_answer: str) -> dict:
    return {
        "topic": topic,
        "question_type": QuestionType.long_answer,
        "difficulty": difficulty,
        "prompt": prompt,
        "max_marks": LONG_MARKS,
        "model_answer": model_answer,
    }


# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------

PYTHON = [
    mcq("Built-in types", EASY,
        "What does len(\"hello\") return?",
        ["4", "5", "6", "It raises a TypeError"], 1),
    mcq("Syntax", EASY,
        "Which keyword begins a function definition in Python?",
        ["func", "define", "def", "function"], 2),
    mcq("Numbers", EASY,
        "In Python 3, what is the type of the result of 3 / 2?",
        ["int", "float", "Decimal", "complex"], 1),
    mcq("Built-in types", EASY,
        "Which of these built-in types is mutable?",
        ["str", "tuple", "frozenset", "list"], 3),
    mcq("Sequences", EASY,
        "What does [10, 20, 30][-1] evaluate to?",
        ["10", "20", "30", "IndexError"], 2),
    mcq("Sequences", EASY,
        "Which list method appends a single element to the end of a list?",
        ["append", "extend", "insert", "add"], 0),
    mcq("Comprehensions", MED,
        "What does [x * x for x in range(4)] produce?",
        ["[1, 4, 9, 16]", "[0, 1, 4, 9]", "[0, 1, 2, 3]", "[0, 1, 4, 9, 16]"], 1),
    mcq("Dictionaries", MED,
        "Given d = {\"a\": 1}, what does d.get(\"b\", 0) return?",
        ["KeyError", "None", "0", "False"], 2),
    mcq("Functions", MED,
        "In def f(items=[]): items.append(1); return items, what happens across repeated calls to f()?",
        [
            "A fresh empty list is created on every call",
            "The same list object is reused, so it grows on every call",
            "Python raises a SyntaxError for mutable defaults",
            "The default is deep-copied on every call",
        ], 1),
    mcq("Context managers", MED,
        "What does the with statement guarantee?",
        [
            "The block runs in a separate thread",
            "The context manager's __exit__ runs even if the block raises",
            "Exceptions inside the block are silently swallowed",
            "The block runs only if no exception was raised earlier",
        ], 1),
    mcq("Functions", MED,
        "In a function signature, what does *args collect?",
        [
            "Keyword arguments, into a dict",
            "Extra positional arguments, into a tuple",
            "Extra positional arguments, into a list",
            "Default values, into a tuple",
        ], 1),
    mcq("Built-in types", MED,
        "Which statement about tuples is true?",
        [
            "They are immutable and may hold values of mixed types",
            "They are mutable but may only hold one type",
            "They cannot be nested",
            "They support append() but not insert()",
        ], 0),
    mcq("Strings", MED,
        "What does \"a,b,,c\".split(\",\") return?",
        [
            "['a', 'b', 'c']",
            "['a', 'b', '', 'c']",
            "['a', 'b', None, 'c']",
            "['a,b,,c']",
        ], 1),
    mcq("Sequences", MED,
        "Given a = [1, 2, 3] and b = a[:], what happens when b[0] is reassigned?",
        [
            "a[0] changes too, because the slice is a view",
            "a is unchanged, because the slice made a new list",
            "A TypeError is raised",
            "Both a and b become empty",
        ], 1),
    mcq("Concurrency", HARD,
        "What does CPython's Global Interpreter Lock prevent?",
        [
            "Two processes writing to the same file at once",
            "Two threads in one process executing Python bytecode at the same time",
            "A thread from being interrupted mid-statement",
            "Deadlocks between threads",
        ], 1),
    mcq("Numbers", HARD,
        "What does print(0.1 + 0.2 == 0.3) output?",
        ["True", "False", "0.30000000000000004", "It raises a ValueError"], 1),
    mcq("Classes", HARD,
        "Which decorator makes a method callable on the class itself and passes the class as its first argument?",
        ["@staticmethod", "@property", "@classmethod", "@abstractmethod"], 2),
    mcq("Generators", HARD,
        "What happens when you call a function whose body contains a yield?",
        [
            "The body runs immediately and returns the first yielded value",
            "A generator object is returned and the body does not run yet",
            "A TypeError is raised unless the call is inside a for loop",
            "The body runs to completion and returns a list of yielded values",
        ], 1),

    short("Built-in types", EASY,
          "State two differences between a Python list and a Python tuple.",
          "A list is mutable: elements can be added, removed or reassigned after creation. A tuple is "
          "immutable, so it cannot be changed once built. Because a tuple of hashable items is itself "
          "hashable, a tuple can be used as a dictionary key or set member while a list cannot. Lists "
          "are the usual choice for a homogeneous, growing collection; tuples for a fixed-size record."),
    short("Style", EASY,
          "What is PEP 8, and name two conventions it sets out.",
          "PEP 8 is the official style guide for Python code. Conventions it defines include four "
          "spaces per indentation level, snake_case for function and variable names, CapWords for "
          "class names, a maximum line length of 79 characters, and two blank lines between "
          "top-level definitions. Any two of these earn full credit."),
    short("Classes", MED,
          "What is the purpose of the __init__ method?",
          "__init__ is the initialiser: Python calls it automatically just after a new instance has "
          "been created, so it can set the instance's starting attribute values. It receives the new "
          "instance as self plus whatever arguments were passed to the class call. It is not the "
          "constructor in the strict sense - __new__ allocates the object - and it must return None."),
    short("Tooling", MED,
          "What is a virtual environment and why would you use one per project?",
          "A virtual environment is an isolated directory holding its own Python interpreter link and "
          "its own site-packages. Installing into it leaves the system Python untouched. One per "
          "project means two projects can depend on different, incompatible versions of the same "
          "library, and the exact dependency set can be captured with pip freeze and reproduced "
          "elsewhere."),
    short("Copying", MED,
          "Explain the difference between a shallow copy and a deep copy.",
          "A shallow copy creates a new outer container but stores references to the same inner "
          "objects, so mutating a nested object is visible through both copies. A deep copy "
          "recursively copies the nested objects too, so the two structures share nothing and can be "
          "mutated independently. copy.copy() does the former and copy.deepcopy() the latter; a deep "
          "copy costs more time and memory."),
    short("Scope", HARD,
          "Describe the LEGB rule for name resolution.",
          "When a name is read, Python searches four scopes in order: Local (names bound in the "
          "current function), Enclosing (the local scope of any enclosing function, for closures), "
          "Global (module level) and Built-in (the builtins module). The first match wins and the "
          "search stops. Assigning to a name makes it local unless global or nonlocal is declared."),
    short("Typing", HARD,
          "What is duck typing, and what does it mean for how you write Python functions?",
          "Duck typing means an object's suitability is decided by the methods and attributes it "
          "actually provides, not by its declared class - if it supports the operations used, it "
          "works. In practice a function should depend on behaviour, for example that its argument "
          "is iterable or has a .read() method, rather than checking isinstance against a concrete "
          "type, which keeps it usable with any compatible object."),

    essay("Exceptions", MED,
          "Explain exception handling in Python. Cover try, except, else and finally, and say when "
          "defining a custom exception class is worthwhile.",
          "Code that may fail goes in the try block. Each except clause names the exception types it "
          "handles and runs only if a matching exception is raised; clauses are tested in order, so "
          "specific types must precede general ones. The optional else block runs only when the try "
          "block completed without raising, which keeps code that must not be guarded out of the try. "
          "The finally block always runs - on success, on a handled exception, on an unhandled one, "
          "and on return - and is where cleanup such as closing a file or releasing a lock belongs, "
          "though a context manager usually expresses that better. A bare except: is poor practice "
          "because it also catches KeyboardInterrupt and SystemExit. A custom exception subclassing "
          "Exception is worthwhile when callers need to distinguish a failure specific to your "
          "library from unrelated built-in errors, so they can catch precisely that condition; the "
          "class can also carry structured attributes describing what failed."),
    essay("Identity and equality", MED,
          "Explain the difference between is and ==, giving an example of each, and describe the "
          "interning behaviour that makes this confusing for small integers and short strings.",
          "== calls __eq__ and asks whether two objects are considered equal in value; is asks "
          "whether two names refer to the very same object in memory. [1, 2] == [1, 2] is True while "
          "[1, 2] is [1, 2] is False, because two separate lists hold equal contents. is should be "
          "used for singletons - x is None is the correct idiom, since a custom __eq__ could make "
          "== None misbehave. The confusion arises from interning: CPython caches small integers "
          "(roughly -5 to 256) and reuses string literals that look like identifiers, so a = 100; "
          "b = 100; a is b is True, while a = 1000; b = 1000; a is b is typically False. That "
          "caching is an implementation detail, not a language guarantee, so code must never rely "
          "on it and must compare values with ==."),
    essay("Decorators", HARD,
          "Explain what a decorator is, how the @ syntax desugars, and write out the order in which "
          "code runs when a decorated function is called.",
          "A decorator is a callable that takes a function and returns a replacement, used to add "
          "behaviour without editing the original body. @log above def f(): ... is exactly "
          "f = log(f) evaluated immediately after the def, so the decorator runs once at definition "
          "time and the name f is rebound to whatever it returned. A typical decorator defines an "
          "inner wrapper that accepts *args and **kwargs, does its work before and after calling the "
          "original, and returns the original's result; functools.wraps copies __name__, __doc__ and "
          "similar metadata onto the wrapper so introspection still works. At call time the order is: "
          "the caller invokes the name, which is the wrapper; the wrapper's pre-work runs; the "
          "original function runs; the wrapper's post-work runs; the wrapper returns. Stacked "
          "decorators apply bottom-up at definition time, so the topmost one is the outermost wrapper "
          "and its pre-work runs first. A decorator that itself takes arguments needs a third layer: "
          "the outer call returns the actual decorator."),
    essay("Iteration", HARD,
          "Explain the iterator protocol and how generators implement it. Describe the memory "
          "advantage generators give over building a list.",
          "An iterable is any object with __iter__ returning an iterator. An iterator has __next__, "
          "which returns the next item or raises StopIteration when exhausted, and an __iter__ that "
          "returns itself. A for loop calls iter() once, then next() repeatedly, and stops on "
          "StopIteration. A generator function - any function containing yield - returns a generator "
          "object that implements this protocol automatically. Calling it does not run the body; the "
          "body advances only when next() is called, runs to the next yield, hands back that value "
          "and freezes, keeping local variables and the instruction pointer alive until resumed. "
          "Returning from the body raises StopIteration. The memory advantage is that only one item "
          "exists at a time: reading a ten-million-line file with a generator holds a single line, "
          "whereas building a list holds all ten million. This makes generators suitable for streams "
          "of unknown or unbounded length, at the cost of being single-pass and not indexable."),
    essay("Memory management", HARD,
          "Explain how CPython manages memory. Cover reference counting, why it alone is not "
          "sufficient, and what the cyclic garbage collector adds.",
          "Every CPython object carries a count of how many references point at it. Binding a new "
          "name, appending to a container or passing to a function increments it; a name going out of "
          "scope, being reassigned or deleted decrements it. When the count reaches zero the object "
          "is freed immediately and its own references are decremented in turn, which is why CPython "
          "reclaims most memory promptly and deterministically. Reference counting alone cannot "
          "reclaim reference cycles: if a refers to b and b refers to a, both counts stay at one even "
          "after every outside name is gone, so the pair leaks. The cyclic garbage collector exists "
          "for exactly this. It tracks container objects that can participate in cycles, and "
          "periodically finds groups whose references come only from inside the group, then frees "
          "them. It is generational - objects are placed in one of three generations, new objects are "
          "examined most often, and survivors are promoted - on the observation that most objects die "
          "young, so scanning old objects rarely keeps the cost low. The gc module exposes manual "
          "collection and can be disabled if an application's allocation pattern is known to be "
          "acyclic."),
]


# ---------------------------------------------------------------------------
# Java
# ---------------------------------------------------------------------------

JAVA = [
    mcq("Syntax", EASY,
        "Which keyword makes one class inherit from another?",
        ["implements", "extends", "inherits", "derives"], 1),
    mcq("Syntax", EASY,
        "What is the correct signature of a Java application's entry point?",
        [
            "public void main(String[] args)",
            "static void main(String args)",
            "public static void main(String[] args)",
            "public static main(String[] args)",
        ], 2),
    mcq("Primitives", EASY,
        "How many bits does a Java int occupy?",
        ["8", "16", "32", "64"], 2),
    mcq("Primitives", EASY,
        "Which of these is NOT a primitive type in Java?",
        ["boolean", "char", "double", "String"], 3),
    mcq("Packages", EASY,
        "Which package is imported into every Java source file automatically?",
        ["java.util", "java.io", "java.lang", "java.base"], 2),
    mcq("Modifiers", EASY,
        "Which access modifier restricts a member to its own class only?",
        ["private", "protected", "public", "default (package-private)"], 0),
    mcq("Modifiers", MED,
        "What does declaring a variable final mean?",
        [
            "Its value can never change, including the object it points at",
            "It cannot be reassigned once initialised",
            "It becomes a compile-time constant in all cases",
            "It cannot be read outside its own class",
        ], 1),
    mcq("Strings", MED,
        "For two String references, what does == compare?",
        [
            "The characters in each string",
            "The references, that is whether both point at the same object",
            "The hash codes of both strings",
            "The lengths of both strings",
        ], 1),
    mcq("Collections", MED,
        "Which collection interface forbids duplicate elements?",
        ["List", "Set", "Queue", "Map"], 1),
    mcq("Methods", MED,
        "What is method overloading?",
        [
            "Several methods sharing a name but differing in parameter list, resolved at compile time",
            "A subclass replacing a superclass method, resolved at run time",
            "A method calling itself recursively",
            "A method declared both static and abstract",
        ], 0),
    mcq("Platform", MED,
        "What executes compiled Java bytecode?",
        ["The Java compiler (javac)", "The Java Virtual Machine", "The operating system directly", "The class loader"], 1),
    mcq("Interfaces", MED,
        "An interface method that carries an implementation body must be declared as what?",
        ["final", "abstract", "default", "synchronized"], 2),
    mcq("Modifiers", MED,
        "What does static on a field mean?",
        [
            "The field belongs to the class, with one copy shared by all instances",
            "The field cannot be reassigned",
            "The field is visible only inside its package",
            "The field is initialised lazily on first access",
        ], 0),
    mcq("Strings", HARD,
        "Given String a = \"hi\"; String b = \"hi\"; what does a == b evaluate to, and why?",
        [
            "false, because each literal creates a new object",
            "true, because both literals refer to the same interned object in the string pool",
            "false, because String does not define ==",
            "It does not compile",
        ], 1),
    mcq("Exceptions", HARD,
        "Which of these is an unchecked exception?",
        ["IOException", "SQLException", "NullPointerException", "ClassNotFoundException"], 2),
    mcq("Resources", HARD,
        "What must a class implement to be usable in a try-with-resources statement?",
        ["Serializable", "Cloneable", "AutoCloseable", "Comparable"], 2),
    mcq("Generics", HARD,
        "What does type erasure mean for Java generics?",
        [
            "Generic type arguments are checked at compile time and removed from the bytecode",
            "Generic types are resolved only at run time via reflection",
            "Generic classes cannot be subclassed",
            "Every generic type is compiled into a separate class",
        ], 0),
    mcq("Collections", HARD,
        "How do HashMap and TreeMap differ in iteration order?",
        [
            "Both iterate in insertion order",
            "HashMap iterates in sorted key order, TreeMap in insertion order",
            "HashMap gives no order guarantee, TreeMap iterates in sorted key order",
            "Both iterate in sorted key order",
        ], 2),

    short("Platform", EASY,
          "What is the Java Virtual Machine, and what does it give Java programs?",
          "The JVM is the run-time engine that loads and executes compiled Java bytecode. javac "
          "compiles source to platform-independent .class bytecode, and a JVM built for each "
          "operating system executes it, which is what 'write once, run anywhere' means. The JVM also "
          "provides memory management and garbage collection, bytecode verification for safety, and "
          "just-in-time compilation of hot code paths to native instructions."),
    short("Platform", EASY,
          "Distinguish the JDK from the JRE.",
          "The JRE, the Java Runtime Environment, is what is needed to run a Java program: the JVM "
          "plus the standard class libraries. The JDK, the Java Development Kit, is a superset that "
          "adds the development tools - the javac compiler, the jar packager, the javadoc generator "
          "and the debugger - and contains a JRE within it. Running a program needs only a JRE; "
          "compiling one needs the JDK."),
    short("Abstraction", MED,
          "How does an interface differ from an abstract class?",
          "An interface declares a contract of method signatures; a class may implement any number of "
          "them, which is how Java allows multiple inheritance of type. It cannot hold instance state, "
          "only public static final constants, though since Java 8 it may carry default and static "
          "method bodies. An abstract class can hold instance fields, constructors and both abstract "
          "and concrete methods, but a class may extend only one. Use an interface for an unrelated "
          "capability several classes can offer; use an abstract class to share state and partial "
          "implementation across a family of related classes."),
    short("Exceptions", MED,
          "Explain the difference between checked and unchecked exceptions.",
          "Checked exceptions extend Exception but not RuntimeException; the compiler forces every "
          "caller either to catch them or to declare them with throws. They model recoverable, "
          "expected conditions outside the program's control such as a missing file or a dropped "
          "connection. Unchecked exceptions extend RuntimeException, or Error, and carry no compiler "
          "obligation. They model programming defects such as dereferencing null or indexing past the "
          "end of an array, which should be fixed rather than caught."),
    short("Primitives", MED,
          "What is autoboxing, and name one hazard it introduces.",
          "Autoboxing is the compiler's automatic conversion between a primitive and its wrapper "
          "class, so an int can be added to a List<Integer> and an Integer used in arithmetic without "
          "an explicit cast. The hazards are that unboxing a null wrapper throws a "
          "NullPointerException, that == between two wrappers compares references rather than values "
          "outside the cached range of roughly -128 to 127, and that boxing inside a tight loop "
          "allocates objects and costs performance."),
    short("Collections", HARD,
          "What is hashCode() for, and what contract must it keep with equals()?",
          "hashCode() returns an int used by hash-based collections such as HashMap and HashSet to "
          "choose a bucket, so that lookup need not compare against every element. The contract is "
          "that two objects equal under equals() must return the same hashCode, and that hashCode "
          "must stay consistent while the object's equality-relevant state is unchanged. Unequal "
          "objects may share a hash code - that is a collision, resolved by comparing with equals "
          "within the bucket. Overriding equals without overriding hashCode breaks the contract and "
          "the object goes missing from any hash-based collection."),
    short("Memory", HARD,
          "Describe Java garbage collection at a high level.",
          "The JVM reclaims heap objects that are no longer reachable from any GC root - live thread "
          "stacks, static fields, JNI references. Reachability, not reference counting, is the test, "
          "so cycles of otherwise unreachable objects are collected. Most collectors are generational: "
          "new objects are allocated in a small young generation collected often and cheaply, because "
          "most objects die young, and survivors are promoted to an old generation collected less "
          "frequently. Collection is automatic and non-deterministic - System.gc() is only a hint - "
          "so memory leaks in Java take the form of unwanted references that keep objects reachable."),

    essay("OOP", MED,
          "Explain the four pillars of object-oriented programming and how Java expresses each.",
          "Encapsulation bundles state with the methods that act on it and hides the internals: "
          "fields are declared private and reached through public accessors, so an invariant can be "
          "enforced in one place and the representation changed without breaking callers. "
          "Inheritance lets a class extend another and reuse its members, expressing an is-a "
          "relationship; Java allows single class inheritance with extends, and multiple inheritance "
          "of type through implements. Polymorphism lets one reference type stand for many concrete "
          "types: a variable declared as the supertype can hold any subtype, and a call on it "
          "dispatches to the subtype's override at run time. Abstraction exposes only what a caller "
          "needs, through interfaces and abstract classes that state what an object does while "
          "leaving how to the implementation. Together these let a program depend on stable contracts "
          "rather than concrete classes, which is what makes it extensible."),
    essay("Collections", MED,
          "Describe the Java Collections Framework. Cover List, Set and Map, name a common "
          "implementation of each, and say when you would choose each.",
          "The framework is a set of interfaces describing collection behaviour plus implementations "
          "with different performance characteristics. List is an ordered sequence allowing "
          "duplicates and indexed access; ArrayList is backed by an array, giving constant-time "
          "get and amortised constant-time append, while LinkedList gives cheap insertion and removal "
          "at the ends but linear indexing. Set forbids duplicates; HashSet gives constant-time "
          "membership tests with no order guarantee, LinkedHashSet preserves insertion order, and "
          "TreeSet keeps elements sorted at logarithmic cost. Map stores key-value pairs with unique "
          "keys; HashMap is the general-purpose choice, TreeMap keeps keys sorted, and "
          "ConcurrentHashMap is safe under concurrent access. Choose List when order and duplicates "
          "matter, Set when only membership matters, and Map when values are looked up by key. "
          "HashSet and HashMap depend on correct equals and hashCode implementations; TreeSet and "
          "TreeMap depend on Comparable or a supplied Comparator."),
    essay("Polymorphism", HARD,
          "Explain method overriding and dynamic dispatch. Contrast them with overloading and say "
          "when each is resolved.",
          "Overriding is a subclass supplying its own implementation of a method inherited from a "
          "superclass, with the same name, parameter list and a compatible return type. Dynamic "
          "dispatch is the mechanism that makes it work: when a method is called on a reference, the "
          "JVM looks at the actual object's class at run time and invokes that class's version, "
          "walking up the hierarchy until it finds one. So an Animal reference holding a Dog runs "
          "Dog's speak(), even though the compiler only knew about Animal. This is what lets a method "
          "accept a supertype and behave correctly for any subtype passed to it. Overloading is "
          "different in every respect: several methods share a name but differ in parameter list, and "
          "the compiler picks one from the static types of the arguments, so the choice is fixed at "
          "compile time and cannot vary with the run-time object. The practical consequence is that "
          "overriding is the extension point of a design while overloading is only convenience. "
          "Fields are also resolved statically, so shadowing a field in a subclass does not behave "
          "like overriding and is best avoided. Marking a method final or private removes it from "
          "dynamic dispatch."),
    essay("Memory", HARD,
          "Explain the Java memory model as a programmer sees it: what lives on the stack, what "
          "lives on the heap, and what that implies for passing arguments.",
          "Each thread has its own stack, made of one frame per active method call. A frame holds "
          "that call's local variables, its parameters and its return address, and is discarded when "
          "the method returns, so stack memory is reclaimed automatically in strict order. Primitives "
          "declared as locals live directly in the frame. The heap is shared by all threads and holds "
          "every object and array, including the objects that instance fields point at; a local "
          "variable of a reference type holds only a reference into the heap, not the object itself. "
          "Class metadata and static fields live in the metaspace, alongside the interned string "
          "pool. The consequence for argument passing is that Java is always pass-by-value, but for "
          "reference types the value copied is the reference: a method cannot make the caller's "
          "variable point at a different object, yet it can mutate the object both now refer to. That "
          "is why passing a StringBuilder and appending to it is visible to the caller, while "
          "reassigning the parameter is not. Deep recursion exhausts the stack and throws "
          "StackOverflowError; retaining too many reachable objects exhausts the heap and throws "
          "OutOfMemoryError."),
    essay("Concurrency", HARD,
          "Explain multithreading in Java. Cover how a thread is created, what a race condition is, "
          "and how synchronized addresses it.",
          "A thread is an independent path of execution within one process, sharing the heap with "
          "every other thread in that process. Java creates one either by subclassing Thread and "
          "overriding run(), or, preferably, by passing a Runnable to a Thread or submitting it to an "
          "ExecutorService, which decouples the task from the thread that runs it and allows pooling. "
          "Calling start() schedules the thread; calling run() directly merely executes it on the "
          "current thread. A race condition arises when two threads access shared mutable state and "
          "at least one writes, and the result depends on scheduling. The classic case is count++, "
          "which is three operations - read, add, write - so two threads can both read the same value "
          "and one increment is lost. The synchronized keyword fixes this by making a method or block "
          "acquire an intrinsic lock, so only one thread at a time may execute it for a given object, "
          "and by establishing a happens-before relationship that makes one thread's writes visible "
          "to the next thread to acquire the lock. Visibility alone can be handled by volatile, which "
          "prevents caching a field in a register but gives no atomicity. Over-synchronising costs "
          "throughput and risks deadlock when two threads acquire the same locks in opposite orders, "
          "so the modern preference is immutable objects, the atomic classes and the "
          "java.util.concurrent collections over hand-written locking."),
]


# ---------------------------------------------------------------------------
# Computer Networks
# ---------------------------------------------------------------------------

NETWORKS = [
    mcq("OSI model", EASY,
        "How many layers does the OSI reference model define?",
        ["4", "5", "7", "9"], 2),
    mcq("Transport", EASY,
        "Which transport-layer protocol is connection-oriented and reliable?",
        ["UDP", "TCP", "ICMP", "ARP"], 1),
    mcq("Application", EASY,
        "Which port does unencrypted HTTP use by default?",
        ["21", "25", "80", "443"], 2),
    mcq("Application", EASY,
        "Which port does HTTPS use by default?",
        ["80", "143", "443", "8080"], 2),
    mcq("DNS", EASY,
        "What does the Domain Name System do?",
        [
            "Assigns IP addresses to hosts joining a network",
            "Translates human-readable domain names into IP addresses",
            "Encrypts traffic between a browser and a server",
            "Routes packets between autonomous systems",
        ], 1),
    mcq("Addressing", EASY,
        "How many bits are in an IPv4 address?",
        ["16", "32", "64", "128"], 1),
    mcq("Devices", MED,
        "At which OSI layer does a router primarily operate?",
        ["Layer 1, physical", "Layer 2, data link", "Layer 3, network", "Layer 4, transport"], 2),
    mcq("Devices", MED,
        "At which OSI layer does an Ethernet switch primarily operate?",
        ["Layer 1, physical", "Layer 2, data link", "Layer 3, network", "Layer 7, application"], 1),
    mcq("Configuration", MED,
        "What does DHCP do?",
        [
            "Resolves domain names to addresses",
            "Assigns IP configuration to hosts automatically when they join a network",
            "Encrypts frames on a wireless link",
            "Selects the shortest path between routers",
        ], 1),
    mcq("Addressing", MED,
        "How many bits are in an IPv6 address?",
        ["32", "64", "128", "256"], 2),
    mcq("Transport", MED,
        "What is the correct order of the TCP three-way handshake?",
        ["ACK, SYN, SYN-ACK", "SYN, ACK, SYN-ACK", "SYN, SYN-ACK, ACK", "SYN-ACK, SYN, ACK"], 2),
    mcq("Addressing", MED,
        "Which protocol maps a known IPv4 address to a MAC address on a local network?",
        ["DNS", "ARP", "ICMP", "RARP"], 1),
    mcq("Subnetting", MED,
        "How many usable host addresses does a /24 IPv4 subnet provide?",
        ["128", "254", "255", "256"], 1),
    mcq("Transport", HARD,
        "In TCP congestion control, what does slow start do?",
        [
            "Grows the congestion window exponentially until a threshold is reached",
            "Grows the congestion window by one segment per round trip from the outset",
            "Holds the window fixed until the first loss",
            "Halves the window on every acknowledgement",
        ], 0),
    mcq("Transport", HARD,
        "Which statement about UDP is true?",
        [
            "It retransmits lost datagrams automatically",
            "It guarantees datagrams arrive in the order they were sent",
            "It has no handshake and no ordering or delivery guarantee, with lower overhead than TCP",
            "It establishes a connection but does not check for errors",
        ], 2),
    mcq("NAT", HARD,
        "What does Network Address Translation do?",
        [
            "Encrypts packets leaving a private network",
            "Rewrites source addresses and ports so hosts on a private network share one public address",
            "Assigns domain names to private hosts",
            "Compresses packet headers to save bandwidth",
        ], 1),
    mcq("IP", HARD,
        "What is the purpose of the TTL field in an IPv4 header?",
        [
            "It sets how long a DNS record may be cached",
            "It is decremented at each hop and drops the packet at zero, so packets cannot loop forever",
            "It measures the round-trip time of the packet",
            "It marks the packet's priority for queueing",
        ], 1),
    mcq("Diagnostics", HARD,
        "Which protocol carries the replies that traceroute relies on to map a path?",
        ["ARP", "ICMP", "SNMP", "BGP"], 1),

    short("Addressing", EASY,
          "Distinguish an IP address from a MAC address.",
          "A MAC address is a 48-bit hardware identifier burned into a network interface; it "
          "identifies a device on a single local link and is used by layer 2 to deliver a frame to "
          "the next hop. An IP address is a logical layer 3 address assigned by configuration or "
          "DHCP; it identifies a host within a network and is what routing decisions are made on. An "
          "IP address changes when a device moves to a different network, while its MAC address "
          "normally does not, and ARP is what maps one to the other on a local segment."),
    short("Fundamentals", EASY,
          "What is a network protocol?",
          "A protocol is an agreed set of rules governing how two parties exchange data: the format "
          "and meaning of each message, the order messages may be sent in, and what each side must do "
          "on receiving one, including how errors are signalled. Because both ends implement the same "
          "specification, equipment from different vendors interoperates. HTTP, TCP and IP are "
          "examples, each operating at a different layer."),
    short("Transport", MED,
          "Compare TCP and UDP, and give one application suited to each.",
          "TCP is connection-oriented: it establishes a connection with a three-way handshake, numbers "
          "bytes so the receiver can reorder them, acknowledges data and retransmits what is lost, and "
          "applies flow and congestion control. That reliability costs header size, round trips and "
          "delay. UDP is connectionless and does none of this, sending datagrams that may be lost, "
          "duplicated or reordered, with only a small header and no setup. File transfer, email and "
          "web pages use TCP because every byte must arrive. Live voice or video, DNS queries and "
          "online games use UDP because a late packet is worse than a lost one."),
    short("Performance", MED,
          "Distinguish latency from bandwidth, and explain why a high-bandwidth link can still feel slow.",
          "Latency is the delay before data arrives, measured in milliseconds, and is the sum of "
          "propagation, transmission, queueing and processing delay. Bandwidth is the rate at which "
          "data can be moved once it is flowing, measured in bits per second. A satellite link may "
          "offer high bandwidth yet feel slow because its propagation latency is several hundred "
          "milliseconds, so every request-response round trip is punished. Protocols needing many "
          "sequential round trips, such as a TCP handshake followed by a TLS handshake, are dominated "
          "by latency rather than bandwidth."),
    short("Security", MED,
          "What does a firewall do?",
          "A firewall inspects traffic crossing a boundary and permits or blocks it against a policy. "
          "A stateless packet filter judges each packet on header fields such as source and "
          "destination address, port and protocol. A stateful firewall tracks connections, so replies "
          "to a connection the inside started are allowed while unsolicited inbound traffic is not. "
          "An application-layer firewall inspects payloads and can enforce rules about specific "
          "protocols. The usual default is to deny everything and permit only what is explicitly "
          "needed."),
    short("Devices", HARD,
          "Distinguish a hub, a switch and a router.",
          "A hub is a layer 1 device that repeats an incoming signal out of every other port; all "
          "ports share one collision domain, so it wastes bandwidth and is obsolete. A switch is a "
          "layer 2 device that learns which MAC address sits behind each port and forwards a frame "
          "only to the port that needs it, giving each port its own collision domain while all ports "
          "remain in one broadcast domain. A router is a layer 3 device that joins separate networks, "
          "making forwarding decisions on IP addresses using a routing table, decrementing TTL and "
          "rewriting layer 2 headers at each hop; it separates broadcast domains and is the boundary "
          "between one network and another."),
    short("End to end", HARD,
          "Outline what happens on the network when a user types a URL and presses enter.",
          "The browser checks its own and the operating system's DNS caches, then queries a resolver, "
          "which walks the root, top-level domain and authoritative servers until it returns the "
          "site's IP address. The host determines whether that address is local or remote using its "
          "subnet mask, and uses ARP to find the MAC address of either the destination or the default "
          "gateway. TCP then completes a three-way handshake to port 443, and TLS negotiates keys and "
          "validates the server's certificate. The browser sends an HTTP request over that encrypted "
          "connection, the server responds, and the browser parses the response and issues further "
          "requests for the resources it references."),

    essay("OSI model", MED,
          "Describe the seven layers of the OSI model, saying what each is responsible for and giving "
          "an example at each layer.",
          "Layer 1, physical, moves raw bits over a medium and defines voltages, connectors and "
          "timing; cables, radio and repeaters live here. Layer 2, data link, groups bits into frames "
          "and delivers them across a single link using hardware addresses, detecting errors and "
          "controlling access to a shared medium; Ethernet, Wi-Fi and switches are examples. Layer 3, "
          "network, delivers packets between different networks using logical addressing and routing; "
          "IP, ICMP and routers belong here, and this is where fragmentation and TTL apply. Layer 4, "
          "transport, provides end-to-end delivery between processes identified by port numbers, and "
          "optionally reliability, ordering and flow control; TCP and UDP are the examples. Layer 5, "
          "session, establishes, maintains and re-synchronises dialogues between applications. Layer "
          "6, presentation, handles the representation of data - character encoding, compression and "
          "encryption - so the two ends interpret bytes identically. Layer 7, application, is the "
          "interface programs actually use; HTTP, SMTP, FTP and DNS sit here. Each layer serves the "
          "one above and uses the one below, and adds its own header as data descends the stack, "
          "which is stripped in reverse on the way up. The model is a teaching and troubleshooting "
          "framework: real stacks follow the more compact TCP/IP model, which merges layers 5 to 7."),
    essay("Transport", MED,
          "Explain how a TCP connection is established and how it is closed, naming the flags and "
          "states involved.",
          "Establishment is the three-way handshake. The client sends a segment with the SYN flag set "
          "and an initial sequence number, and enters SYN_SENT. The server, listening, replies with "
          "SYN and ACK set, acknowledging the client's sequence number and supplying its own, and "
          "enters SYN_RECEIVED. The client acknowledges the server's sequence number with an ACK and "
          "enters ESTABLISHED; the server does the same on receiving it. Three messages are needed "
          "because both directions are independent and each side must have its sequence number "
          "acknowledged; random initial sequence numbers also make blind injection harder. Teardown "
          "is a four-way exchange because each direction closes separately. The side finishing sends "
          "FIN and enters FIN_WAIT_1; the peer acknowledges it, at which point that direction is "
          "half-closed and the peer may still send. When the peer has finished it sends its own FIN, "
          "which the first side acknowledges before entering TIME_WAIT. TIME_WAIT lasts twice the "
          "maximum segment lifetime so a delayed duplicate cannot be mistaken for data on a new "
          "connection reusing the same port pair, and so a lost final ACK can be retransmitted. An "
          "RST aborts a connection immediately without this orderly exchange, discarding any data in "
          "flight."),
    essay("DNS", HARD,
          "Explain DNS resolution end to end, covering the recursive resolver, the root, TLD and "
          "authoritative servers, and the role of caching.",
          "An application asks its configured recursive resolver for a name, and expects a final "
          "answer rather than a referral. The resolver first checks its cache. On a miss it queries a "
          "root server, which is authoritative for nothing but the root zone and replies with a "
          "referral to the servers for the relevant top-level domain, say .org. The resolver queries "
          "a .org server, which refers it to the authoritative name servers for the specific domain. "
          "The resolver queries one of those, which holds the actual zone file and returns the A or "
          "AAAA record. The resolver caches the answer and returns it to the client. The queries the "
          "resolver makes are iterative - each server answers with what it knows or a referral - "
          "while the query the client made is recursive. Caching is what makes the system viable: "
          "every record carries a TTL saying how long it may be held, so the root and TLD servers are "
          "consulted rarely, and answers are cached in the resolver, the operating system stub and "
          "often the browser. The cost is that a record changed at the authoritative server remains "
          "stale elsewhere until its TTL expires, which is why administrators lower the TTL before a "
          "planned migration. DNS runs over UDP port 53 for small answers, falling back to TCP when a "
          "response is too large or a zone transfer is requested, and DNSSEC adds signatures so a "
          "resolver can verify an answer was not forged."),
    essay("Transport", HARD,
          "Explain the difference between TCP flow control and TCP congestion control, and describe "
          "the mechanism each uses.",
          "The two solve different problems and are often confused because both throttle the sender. "
          "Flow control protects the receiver from being overwhelmed. Every acknowledgement carries a "
          "window field stating how much buffer space the receiver has free, and the sender may not "
          "have more unacknowledged data than that in flight. If the application is slow to read, the "
          "window shrinks and can reach zero, stopping the sender until a window update arrives; the "
          "sender sends periodic window probes so a lost update cannot deadlock the connection. "
          "Congestion control protects the network between the two hosts, which sends no such "
          "signals, so the sender must infer capacity. It maintains a congestion window and sends the "
          "smaller of that and the receiver's window. Slow start begins with a small window and "
          "doubles it each round trip until a threshold is reached or loss occurs, probing capacity "
          "quickly. Congestion avoidance then grows the window by roughly one segment per round trip, "
          "additive increase. On three duplicate acknowledgements, fast retransmit resends the "
          "missing segment and fast recovery halves the window, multiplicative decrease. On a "
          "retransmission timeout, treated as severe congestion, the window collapses to one segment "
          "and slow start begins again. The sawtooth this produces is what shares a bottleneck link "
          "roughly fairly between competing flows."),
    essay("Security", HARD,
          "Explain how HTTPS establishes a secure channel. Cover the TLS handshake, certificates and "
          "what the resulting connection does and does not protect.",
          "HTTPS is HTTP carried inside TLS. After TCP connects, the client sends a ClientHello "
          "listing the TLS versions and cipher suites it supports, a random value, and the server "
          "name it wants. The server replies with its chosen parameters, its own random value and its "
          "certificate chain. The certificate binds the server's public key to its domain name and is "
          "signed by a certificate authority; the client checks that the signature chain leads to a "
          "CA it trusts, that the name matches the site requested, and that the certificate is "
          "neither expired nor revoked. The two sides then perform an ephemeral Diffie-Hellman "
          "exchange, deriving a shared secret that neither the certificate nor recorded traffic "
          "alone reveals - this is forward secrecy, so a later compromise of the server's private key "
          "does not decrypt past sessions. From that secret both derive symmetric keys, and the rest "
          "of the session uses fast symmetric encryption with an authenticated mode that also detects "
          "tampering. TLS 1.3 completes this in one round trip and removes the older, weaker options. "
          "What the result protects is confidentiality, integrity and server authentication for data "
          "in transit. What it does not protect is the data once it reaches either end, the identity "
          "of the site the user chose to visit if that was already wrong, or the metadata an observer "
          "still sees - the destination IP address, the timing and the size of traffic, and "
          "historically the server name in the handshake."),
]


# ---------------------------------------------------------------------------
# DBMS
# ---------------------------------------------------------------------------

DBMS = [
    mcq("SQL basics", EASY,
        "What does SQL stand for?",
        ["Sequential Query Language", "Structured Query Language", "Standard Question Language", "Simple Query Logic"], 1),
    mcq("SQL basics", EASY,
        "Which clause filters the rows a SELECT returns?",
        ["ORDER BY", "GROUP BY", "WHERE", "HAVING"], 2),
    mcq("Keys", EASY,
        "Which constraint uniquely identifies each row of a table?",
        ["Foreign key", "Primary key", "Check constraint", "Unique index"], 1),
    mcq("SQL basics", EASY,
        "Which statement removes every row from a table but leaves the table itself in place?",
        ["DROP TABLE", "DELETE TABLE", "TRUNCATE TABLE", "REMOVE TABLE"], 2),
    mcq("SQL basics", EASY,
        "Which clause sorts the rows a query returns?",
        ["SORT BY", "ORDER BY", "GROUP BY", "ARRANGE BY"], 1),
    mcq("SQL basics", EASY,
        "Which aggregate function counts the rows in a group?",
        ["SUM()", "TOTAL()", "COUNT()", "NUMBER()"], 2),
    mcq("Transactions", MED,
        "In the ACID properties, what does the D stand for?",
        ["Distribution", "Determinism", "Durability", "Dependency"], 2),
    mcq("Joins", MED,
        "Which join returns only the rows that have a match in both tables?",
        ["LEFT JOIN", "RIGHT JOIN", "FULL OUTER JOIN", "INNER JOIN"], 3),
    mcq("Keys", MED,
        "What does a foreign key constraint enforce?",
        [
            "That the column contains no duplicate values",
            "Referential integrity: the value must exist in the referenced table",
            "That the column is never null",
            "That the column is indexed",
        ], 1),
    mcq("Normalisation", MED,
        "Which normal form removes partial dependency on part of a composite primary key?",
        ["1NF", "2NF", "3NF", "BCNF"], 1),
    mcq("Normalisation", MED,
        "Third normal form removes which kind of dependency?",
        ["Partial", "Transitive", "Multivalued", "Circular"], 1),
    mcq("SQL basics", MED,
        "Which clause filters groups produced by GROUP BY?",
        ["WHERE", "HAVING", "FILTER", "QUALIFY"], 1),
    mcq("Indexing", MED,
        "Which index structure is the usual default in a relational database?",
        ["Hash table", "B-tree", "Bitmap", "Skip list"], 1),
    mcq("Joins", MED,
        "What does a LEFT JOIN return?",
        [
            "Only rows matching in both tables",
            "Every row from the left table, with nulls where the right table has no match",
            "Every row from the right table, with nulls where the left has no match",
            "Every combination of rows from both tables",
        ], 1),
    mcq("Isolation", HARD,
        "Which isolation level prevents dirty reads and non-repeatable reads, but still permits phantom reads?",
        ["READ UNCOMMITTED", "READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE"], 2),
    mcq("Isolation", HARD,
        "What is a dirty read?",
        [
            "Reading a row that another transaction has written but not yet committed",
            "Reading the same row twice and getting different values",
            "Reading a row that has since been deleted",
            "Reading from a table with no index",
        ], 0),
    mcq("Indexing", HARD,
        "Which statement about a clustered index is true?",
        [
            "A table may have many clustered indexes",
            "It determines the physical order of rows, so a table may have only one",
            "It stores only the indexed columns, separate from the row data",
            "It can only be built on a nullable column",
        ], 1),
    mcq("NULL handling", HARD,
        "In standard SQL, what does the expression NULL = NULL evaluate to?",
        ["TRUE", "FALSE", "NULL, that is unknown", "It is a syntax error"], 2),

    short("Keys", EASY,
          "What is a primary key, and what rules must it satisfy?",
          "A primary key is the column or set of columns that uniquely identifies each row of a "
          "table. It must be unique across every row and may never be null, and a table may have only "
          "one. The database normally enforces it with a unique index, which also makes lookups by "
          "key fast. A key made of several columns is a composite key. A surrogate key, such as an "
          "auto-generated id, is often preferred to a natural key because it is stable even when the "
          "real-world value changes."),
    short("Keys", EASY,
          "What is a foreign key, and what does it guarantee?",
          "A foreign key is a column or set of columns in one table whose values must match a primary "
          "or unique key in another table, or be null. It guarantees referential integrity: no row "
          "can reference a parent that does not exist, so orphaned rows cannot be created. The "
          "constraint also governs what happens when a parent is changed or deleted, through actions "
          "such as CASCADE, SET NULL or RESTRICT."),
    short("Normalisation", MED,
          "What is normalisation, and what problems does it solve?",
          "Normalisation is the process of organising columns into tables so that each fact is stored "
          "in exactly one place, by decomposing tables according to their functional dependencies. It "
          "removes redundancy, which in turn removes the update anomaly where one copy of a value is "
          "changed and another is missed, the insertion anomaly where a fact cannot be recorded "
          "because unrelated data is unknown, and the deletion anomaly where removing one row "
          "destroys an unrelated fact. The cost is more tables and therefore more joins, which is why "
          "reporting systems sometimes denormalise deliberately."),
    short("SQL basics", MED,
          "Distinguish DELETE, TRUNCATE and DROP.",
          "DELETE is a DML statement that removes rows one at a time, can be restricted with a WHERE "
          "clause, fires triggers, is logged per row and can be rolled back. TRUNCATE is a DDL "
          "statement that removes every row at once by deallocating the pages; it is far faster on a "
          "large table, usually does not fire row triggers, and typically resets identity counters, "
          "but takes no WHERE clause. DROP is DDL that removes the table definition itself along with "
          "its data, indexes and constraints."),
    short("Transactions", MED,
          "What is a transaction, and what does committing one mean?",
          "A transaction is a sequence of operations treated as a single indivisible unit of work: "
          "either all of its effects are applied or none are. It begins explicitly or implicitly, and "
          "ends with COMMIT, which makes its changes permanent and visible to other transactions, or "
          "ROLLBACK, which discards them and restores the prior state. The classic example is a "
          "transfer between two accounts, where debiting one and crediting the other must not be "
          "separable. Committing also means the change survives a crash, which is the durability "
          "guarantee."),
    short("Indexing", HARD,
          "What is an index, and what does it cost?",
          "An index is a separate structure, usually a B-tree, that maps values of one or more columns "
          "to the rows containing them, so the engine can find matching rows without scanning the "
          "whole table. It turns lookups, range scans and sorted retrieval on those columns from "
          "linear into logarithmic work, and can also enforce uniqueness. The cost is storage, and "
          "slower writes, because every insert, update or delete must maintain every affected index. "
          "Indexes on rarely queried columns, or on columns with very few distinct values, often cost "
          "more than they return."),
    short("Indexing", HARD,
          "Distinguish a clustered index from a non-clustered index.",
          "A clustered index determines the physical order in which rows are stored, so the index is "
          "the table; there can be only one per table, and range queries on its key are very "
          "efficient because matching rows are physically adjacent. A non-clustered index is a "
          "separate structure holding the key values with pointers back to the rows, so a table may "
          "have many. Reading columns not held in a non-clustered index requires a second lookup into "
          "the table, which is why including extra columns in the index - a covering index - can "
          "avoid that step."),

    essay("Transactions", MED,
          "Explain the ACID properties, illustrating each with a bank transfer between two accounts.",
          "Atomicity means a transaction is all or nothing. Debiting one account and crediting the "
          "other are one unit, so a crash between the two steps leaves neither applied rather than "
          "money vanishing; the database achieves this by undoing partial work from its log. "
          "Consistency means a transaction moves the database from one valid state to another, "
          "respecting every declared constraint - the sum of the two balances is unchanged, no "
          "balance violates a check constraint, and no foreign key is left dangling. If the "
          "transaction would break a rule it is rejected entirely. Isolation means concurrent "
          "transactions do not observe each other's partial work: a second transaction reading both "
          "balances must not see the debit without the credit, which the engine provides through "
          "locking or multiversion concurrency control, tunable through isolation levels that trade "
          "strictness against throughput. Durability means that once the commit is acknowledged, the "
          "transfer survives a power failure, because the change was written to a persistent "
          "write-ahead log before the commit was reported, and the log can replay it during recovery. "
          "Together the four let application code treat a multi-step change as if it were a single "
          "instruction on a machine no one else is using."),
    essay("Normalisation", MED,
          "Explain first, second and third normal form, working a single example table through each "
          "stage.",
          "Start with an unnormalised Orders table holding order_id, customer_name, customer_city, "
          "and a single column listing several products with their prices. First normal form requires "
          "every column to hold one atomic value and forbids repeating groups, so the product list is "
          "split into one row per product, giving a composite primary key of order_id and product_id. "
          "The table is now in 1NF but every row repeats the customer's name and city. Second normal "
          "form requires every non-key column to depend on the whole composite key, not part of it. "
          "customer_name depends only on order_id, and product_price depends only on product_id, so "
          "both are partial dependencies. Splitting into Orders holding order_id, customer_name and "
          "customer_city, Products holding product_id and product_price, and OrderLines holding the "
          "two keys with quantity, reaches 2NF. Third normal form additionally forbids a non-key "
          "column depending on another non-key column. If customer_city is determined by "
          "customer_id rather than by the order, that is a transitive dependency, removed by "
          "extracting a Customers table holding customer_id, customer_name and customer_city, and "
          "leaving only customer_id in Orders. The result stores each fact once: changing a "
          "customer's city is a single-row update that cannot leave inconsistent copies behind."),
    essay("Joins", HARD,
          "Describe the SQL join types. For each, say which rows it returns and give a situation "
          "where it is the right choice.",
          "An INNER JOIN returns only rows whose join condition is satisfied in both tables, "
          "discarding unmatched rows on either side. It is the right choice when a row is meaningless "
          "without its counterpart, such as listing orders together with the customer who placed "
          "them. A LEFT OUTER JOIN returns every row from the left table, filling the right-hand "
          "columns with nulls where there is no match. It is what to use when the left table is the "
          "subject of the report and the right is optional detail, such as listing every customer "
          "with their order count including those who have ordered nothing; adding a WHERE clause "
          "testing the right side for null turns it into an anti-join that finds exactly those "
          "non-matching rows. A RIGHT OUTER JOIN is its mirror image and is usually rewritten as a "
          "LEFT JOIN with the tables swapped, for readability. A FULL OUTER JOIN returns every row "
          "from both tables, padding with nulls in either direction, which suits reconciling two "
          "datasets when either side may contain rows the other lacks. A CROSS JOIN returns the "
          "Cartesian product of both tables, every combination, which is deliberate only when "
          "generating combinations such as pairing every product with every region. A SELF JOIN is "
          "any of the above with a table joined to itself under two aliases, used for hierarchies "
          "such as matching each employee to their manager. A common defect is filtering the "
          "null-padded side of an outer join in the WHERE clause, which discards the unmatched rows "
          "and silently reduces the query to an inner join; the condition belongs in the ON clause "
          "instead."),
    essay("Concurrency", HARD,
          "Explain concurrency control in a relational database. Cover the read anomalies, the "
          "isolation levels that prevent each, and the two main implementation strategies.",
          "Running transactions concurrently risks four anomalies. A lost update occurs when two "
          "transactions read the same value and both write back, so one write is overwritten. A dirty "
          "read occurs when one transaction reads data another has written but not committed, and "
          "which may yet be rolled back. A non-repeatable read occurs when a transaction reads a row "
          "twice and sees different values because another committed in between. A phantom read "
          "occurs when a transaction reruns a range query and finds rows that were not there before, "
          "because another transaction inserted matching rows. The SQL standard defines four "
          "isolation levels against these. READ UNCOMMITTED permits all of them and is rarely useful. "
          "READ COMMITTED prevents dirty reads by reading only committed data, and is the common "
          "default. REPEATABLE READ additionally guarantees a row read twice yields the same value, "
          "but still permits phantoms in the standard. SERIALIZABLE prevents all of them, giving a "
          "result equivalent to running the transactions one after another, at the highest cost in "
          "blocking or aborts. Two strategies implement this. Pessimistic locking acquires shared "
          "locks for reads and exclusive locks for writes, held to commit under two-phase locking; "
          "it is simple but readers block writers and deadlocks must be detected and one transaction "
          "aborted. Multiversion concurrency control instead keeps several versions of each row, so a "
          "reader sees a consistent snapshot as of its start and never blocks a writer, at the cost "
          "of storing old versions and cleaning them up later. Most modern engines use MVCC for reads "
          "and locking for writes."),
    essay("Query processing", HARD,
          "Explain how a relational database decides how to execute a query, and what a developer can "
          "do to help it.",
          "A query passes through several stages. The parser checks syntax and produces a tree; the "
          "binder resolves table and column names against the catalogue and checks permissions and "
          "types. The rewriter applies transformations that are always safe, such as expanding views, "
          "flattening subqueries into joins and pushing predicates closer to the tables they filter. "
          "The optimiser then enumerates alternative physical plans for the same logical result, "
          "differing in join order, join algorithm and access method, and costs each one. Cost is "
          "estimated, not measured, from statistics the engine maintains about each table: row "
          "counts, the number of distinct values in a column, and histograms of value distribution. "
          "From these it estimates the selectivity of each predicate and therefore how many rows flow "
          "between operators, then scores plans on expected page reads and CPU work. It chooses "
          "between a sequential scan and an index scan depending on how selective the filter is - an "
          "index is a loss when a large fraction of the table qualifies, because random row lookups "
          "cost more than reading pages in order. For joins it chooses among nested loops, which suit "
          "a small outer input with an index on the inner side, hash join, which suits large unsorted "
          "inputs on an equality condition, and merge join, which suits inputs already sorted on the "
          "join key. Bad plans usually trace to bad estimates: stale statistics, a correlation between "
          "columns the optimiser assumes independent, or a predicate it cannot reason about, such as "
          "a function applied to an indexed column, which prevents the index being used at all. A "
          "developer helps by keeping statistics current, writing predicates directly against indexed "
          "columns rather than wrapping them in functions, indexing the columns actually filtered and "
          "joined on, selecting only the columns needed so a covering index can be used, and reading "
          "the plan the engine actually chose with EXPLAIN rather than guessing."),
]


QUESTIONS: Dict[str, List[dict]] = {
    "Python": PYTHON,
    "Java": JAVA,
    "Computer Networks": NETWORKS,
    "DBMS": DBMS,
}


# ---------------------------------------------------------------------------
# Insertion
# ---------------------------------------------------------------------------

def _insert_subject(db: Session, subject: str, specs: List[dict], created_by: Optional[int]) -> int:
    for spec in specs:
        question = Question(
            subject=subject,
            topic=spec["topic"],
            question_type=spec["question_type"],
            difficulty=spec["difficulty"],
            prompt=spec["prompt"],
            max_marks=spec["max_marks"],
            model_answer=spec.get("model_answer"),
            created_by=created_by,
        )
        db.add(question)
        db.flush()  # need question.id before attaching options
        for option in spec.get("options", []):
            db.add(
                Option(
                    question_id=question.id,
                    text=option["text"],
                    is_correct=option["is_correct"],
                )
            )
    return len(specs)


def seed_questions(db: Session) -> Dict[str, int]:
    """
    Insert every subject that has no questions yet.

    Returns {subject: number inserted}, where 0 means the subject was already
    populated and left alone. Attribution goes to the first admin if one
    exists; created_by is nullable, so an unseeded user table is fine.
    """
    admin = db.query(User).filter(User.role == Role.admin).order_by(User.id).first()
    created_by = admin.id if admin else None

    inserted: Dict[str, int] = {}
    for subject, specs in QUESTIONS.items():
        if db.query(Question).filter(Question.subject == subject).count():
            inserted[subject] = 0
            continue
        inserted[subject] = _insert_subject(db, subject, specs, created_by)

    db.commit()
    return inserted


def main() -> None:
    db = SessionLocal()
    try:
        for subject, count in seed_questions(db).items():
            if count:
                print(f"{subject}: inserted {count} questions")
            else:
                print(f"{subject}: skipped (subject already has questions)")
    finally:
        db.close()


if __name__ == "__main__":
    main()

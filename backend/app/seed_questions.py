"""
Seed the question bank with 65 questions per subject × 4 subjects = 260 questions.

Per subject:
  20 MCQ          (1 mark each)
  10 multi-select (2 marks each)
  15 short-answer (2 marks each)
  10 long-answer  (5 marks each)
  10 image_upload (5 marks each)

Run with:
    python -m app.seed_questions
"""

from .database import SessionLocal
from .models import Difficulty, Option, Question, QuestionType, Role, User

db = SessionLocal()

try:
    admin = db.query(User).filter(User.role == Role.admin).first()
    admin_id = admin.id if admin else None

    def add_mcq(subject, topic, prompt, options, correct_index, difficulty=Difficulty.medium):
        q = Question(subject=subject, topic=topic, question_type=QuestionType.mcq,
                     difficulty=difficulty, prompt=prompt, max_marks=1, created_by=admin_id)
        db.add(q); db.flush()
        for i, text in enumerate(options):
            db.add(Option(question_id=q.id, text=text, is_correct=(i == correct_index)))

    def add_multi(subject, topic, prompt, options, correct_indices, difficulty=Difficulty.medium):
        q = Question(subject=subject, topic=topic, question_type=QuestionType.multi_select,
                     difficulty=difficulty, prompt=prompt, max_marks=2, created_by=admin_id)
        db.add(q); db.flush()
        for i, text in enumerate(options):
            db.add(Option(question_id=q.id, text=text, is_correct=(i in correct_indices)))

    def add_short(subject, topic, prompt, model_answer, difficulty=Difficulty.medium):
        db.add(Question(subject=subject, topic=topic, question_type=QuestionType.short_answer,
                        difficulty=difficulty, prompt=prompt, max_marks=2,
                        model_answer=model_answer, created_by=admin_id))

    def add_long(subject, topic, prompt, model_answer, difficulty=Difficulty.medium):
        db.add(Question(subject=subject, topic=topic, question_type=QuestionType.long_answer,
                        difficulty=difficulty, prompt=prompt, max_marks=5,
                        model_answer=model_answer, created_by=admin_id))

    def add_image(subject, topic, prompt, difficulty=Difficulty.medium):
        db.add(Question(subject=subject, topic=topic, question_type=QuestionType.image_upload,
                        difficulty=difficulty, prompt=prompt, max_marks=5, created_by=admin_id))

    def subject_count(subject):
        return db.query(Question).filter(Question.subject == subject).count()

    # =========================================================================
    # PYTHON
    # =========================================================================
    S = "Python"
    if subject_count(S) == 0:
        print(f"Seeding {S}...")

        # MCQ (20)
        add_mcq(S,"Basics","What is the output of type(3.14)?",["<class 'int'>","<class 'float'>","<class 'double'>","<class 'number'>"],1,Difficulty.easy)
        add_mcq(S,"Basics","Which keyword defines a function in Python?",["func","define","def","function"],2,Difficulty.easy)
        add_mcq(S,"Data Structures","Which of the following is immutable?",["list","dict","set","tuple"],3,Difficulty.easy)
        add_mcq(S,"OOP","What does __init__ represent in a Python class?",["A destructor","A class variable","The constructor method","A static method"],2,Difficulty.easy)
        add_mcq(S,"Basics","What will len('hello') return?",["4","5","6","Error"],1,Difficulty.easy)
        add_mcq(S,"Basics","Which operator is used for exponentiation in Python?",["^","**","//","%%"],1,Difficulty.medium)
        add_mcq(S,"Data Structures","Time complexity of appending to a Python list?",["O(1) amortized","O(n)","O(log n)","O(n^2)"],0,Difficulty.medium)
        add_mcq(S,"File Handling","Which file mode opens a file for both reading and writing?",["r","w","r+","a"],2,Difficulty.medium)
        add_mcq(S,"OOP","Which method is called when an object is deleted?",["__del__","__remove__","__end__","__destroy__"],0,Difficulty.medium)
        add_mcq(S,"Exceptions","Which statement manually raises an exception?",["throw","raise","error","except"],1,Difficulty.medium)
        add_mcq(S,"Modules","What does 'import os' allow?",["Work with HTML","Access OS interfaces","Perform math operations","Read JSON"],1,Difficulty.medium)
        add_mcq(S,"Decorators","A decorator takes a function and returns a ___.",["string","class","function","module"],2,Difficulty.medium)
        add_mcq(S,"Comprehensions","What does [x**2 for x in range(5)] return?",["[0,1,4,9,16]","[1,4,9,16,25]","[0,1,2,3,4]","[0,2,4,6,8]"],0,Difficulty.medium)
        add_mcq(S,"Generators","Which keyword creates a generator?",["return","yield","generate","produce"],1,Difficulty.hard)
        add_mcq(S,"Concurrency","Which module provides threading support?",["concurrency","parallel","threading","process"],2,Difficulty.hard)
        add_mcq(S,"Data Structures","Worst-case time complexity of dict lookup?",["O(1)","O(log n)","O(n)","O(n^2)"],2,Difficulty.hard)
        add_mcq(S,"OOP","What is multiple inheritance?",["A class with multiple methods","A class inheriting from more than one base class","A method with multiple arguments","Inheriting from abstract class"],1,Difficulty.hard)
        add_mcq(S,"Closures","What is a closure in Python?",["Function with no return","Nested function capturing outer scope variables","Class with private attrs","Module-level constant"],1,Difficulty.hard)
        add_mcq(S,"Testing","Which module is used for unit testing?",["testtools","unittest","nose","jasmine"],1,Difficulty.hard)
        add_mcq(S,"Memory","The GIL primarily affects?",["Disk I/O","Network calls","Multi-threaded CPU tasks","Memory allocation"],2,Difficulty.hard)

        # Multi-select (10)
        add_multi(S,"Data Structures","Which are valid Python data types? (select all)",["int","char","float","bool","pointer"],[0,2,3],Difficulty.easy)
        add_multi(S,"OOP","Which are features of OOP? (select all)",["Encapsulation","Compilation","Polymorphism","Inheritance","Recursion"],[0,2,3],Difficulty.medium)
        add_multi(S,"Exceptions","Which are built-in Python exceptions? (select all)",["ValueError","NullPointerException","KeyError","TypeError","OutOfBoundsException"],[0,2,3],Difficulty.medium)
        add_multi(S,"Basics","Valid ways to create a list? (select all)",["x = []","x = list()","x = {}","x = [1,2,3]","x = new list()"],[0,1,3],Difficulty.easy)
        add_multi(S,"Modules","Which are standard library modules? (select all)",["os","sys","numpy","json","django"],[0,1,3],Difficulty.medium)
        add_multi(S,"Comprehensions","Which comprehension types does Python support? (select all)",["list","dict","set","tuple","array"],[0,1,2],Difficulty.medium)
        add_multi(S,"OOP","Valid Python access modifiers? (select all)",["public (no prefix)","private (__prefix)","protected (_prefix)","static","abstract"],[0,1,2],Difficulty.hard)
        add_multi(S,"Concurrency","Which support concurrency in Python? (select all)",["threading","multiprocessing","asyncio","GIL","subprocess"],[0,1,2],Difficulty.hard)
        add_multi(S,"File Handling","Which file modes allow writing? (select all)",["r","w","a","r+","rb"],[1,2,3],Difficulty.medium)
        add_multi(S,"Data Structures","Which Python structures maintain insertion order? (select all)",["list","set","dict (3.7+)","tuple","frozenset"],[0,2,3],Difficulty.hard)

        # Short answer (15)
        add_short(S,"Basics","What is the difference between a list and a tuple?","Lists are mutable; tuples are immutable. Lists use [], tuples use ().",Difficulty.easy)
        add_short(S,"Basics","What is PEP 8?","PEP 8 is Python's official style guide covering naming, indentation (4 spaces), line length, and code layout conventions.",Difficulty.easy)
        add_short(S,"Basics","What does the pass statement do?","pass is a no-operation placeholder that makes an empty block syntactically valid without performing any action.",Difficulty.easy)
        add_short(S,"OOP","What is the purpose of self in class methods?","self refers to the current instance, allowing methods to access and modify the object's attributes and call other methods.",Difficulty.easy)
        add_short(S,"Data Structures","What is a Python dictionary?","An insertion-ordered (3.7+) collection of unique-key/value pairs. Keys must be immutable; values can be any type.",Difficulty.easy)
        add_short(S,"Exceptions","What is the purpose of try-except?","try-except handles exceptions: risky code goes in try; the except block catches and handles errors to prevent crashes.",Difficulty.medium)
        add_short(S,"Generators","Difference between a generator and a list?","Generators are lazy — producing values on demand without storing all in memory. Lists store everything upfront. Generators are memory-efficient.",Difficulty.medium)
        add_short(S,"Decorators","What does a Python decorator do?","A decorator wraps a function to extend its behaviour without changing its source code. It takes the function, adds logic in a wrapper, and returns the wrapper.",Difficulty.medium)
        add_short(S,"Modules","Difference between 'import module' and 'from module import name'?","import module loads the whole module (use dot notation). from module import name brings a specific name directly into the namespace.",Difficulty.medium)
        add_short(S,"Memory","What is garbage collection in Python?","Python uses reference counting to free memory when refcount hits 0. The gc module handles cyclic references that refcounting cannot resolve.",Difficulty.medium)
        add_short(S,"OOP","What is method overriding?","A subclass defines a method with the same name as a parent method, replacing the parent's version when called on a subclass object.",Difficulty.medium)
        add_short(S,"Closures","What is a lambda function?","An anonymous single-expression function defined with lambda. It can take multiple parameters but only one expression whose result is returned.",Difficulty.medium)
        add_short(S,"Concurrency","What is the Global Interpreter Lock (GIL)?","A mutex in CPython allowing only one thread to execute bytecode at a time. Prevents true CPU parallelism for threads but doesn't affect I/O-bound tasks or multiprocessing.",Difficulty.hard)
        add_short(S,"Data Structures","How does Python implement a dict internally?","Python dicts use a hash table with open addressing. Keys are hashed to indices; the table resizes when load factor exceeds ~2/3, keeping O(1) average access.",Difficulty.hard)
        add_short(S,"Testing","Difference between assertEqual and assertIs in unittest?","assertEqual checks value equality (==). assertIs checks reference identity (is). assertEqual([1],[1]) passes; assertIs([1],[1]) fails.",Difficulty.hard)

        # Long answer (10)
        add_long(S,"OOP","Explain the four pillars of OOP with Python examples.","(1) Encapsulation: bundling data+methods, hiding internals with _ and __. (2) Abstraction: expose only essentials via abc. (3) Inheritance: class Child(Parent) reuses parent attributes/methods. (4) Polymorphism: same method name behaves differently per class (e.g. __str__, method overriding). Each pillar promotes modular, reusable, maintainable code.",Difficulty.medium)
        add_long(S,"Data Structures","Compare lists, tuples, sets, and dicts. When would you use each?","List: mutable, ordered, allows duplicates — ordered collections needing modification. Tuple: immutable, ordered — fixed records, faster than lists. Set: mutable, unordered, no duplicates — membership tests, deduplication. Dict: mutable, key-value, ordered (3.7+) — mapping/lookup. Choice depends on mutability, order, and access pattern.",Difficulty.medium)
        add_long(S,"Exceptions","Describe Python's exception hierarchy and how to create custom exceptions.","Exceptions inherit from BaseException; user exceptions from Exception. Create custom: class MyError(Exception): def __init__(self, msg): super().__init__(msg). Raise with raise MyError('msg'). Hierarchy allows specific catching. Use finally for cleanup, else for success path.",Difficulty.medium)
        add_long(S,"Concurrency","Compare threading, multiprocessing, and asyncio. When is each appropriate?","Threading: shared memory, limited by GIL — best for I/O-bound tasks. Multiprocessing: separate processes, own GIL — best for CPU-bound tasks. asyncio: single-threaded event loop with async/await — best for high-concurrency I/O. Use asyncio for async servers, multiprocessing for computation, threading for simple I/O.",Difficulty.hard)
        add_long(S,"Decorators","Explain decorators in depth, including decorators with arguments.","Basic: def dec(func): def wrapper(*a,**kw): ...; return func(*a,**kw); return wrapper. With args: add outer function returning the decorator. Use @functools.wraps(func) to preserve metadata. Decorators enable cross-cutting concerns: logging, timing, access control, retry logic.",Difficulty.hard)
        add_long(S,"Memory","Describe Python's memory management: reference counting, gc module, and memory pools.","Reference counting frees objects when refcount=0. gc module (generational GC) handles cycles. CPython uses pymalloc memory pools for small objects (<512B) to reduce fragmentation. Developers can profile with tracemalloc and force GC with gc.collect().",Difficulty.hard)
        add_long(S,"OOP","Explain metaclasses in Python. What problem do they solve?","A metaclass is the class of a class, controlling how classes are created. Default metaclass is type. Uses: enforcing standards (all methods need docstrings), auto-registration, ORMs. Defined with class Meta(type): def __new__(mcs,name,bases,ns): ... Applied with class MyClass(metaclass=Meta). Prefer class decorators or __init_subclass__ for simpler cases.",Difficulty.hard)
        add_long(S,"Generators","Explain generators, generator expressions, and the send() method.","Generator functions use yield to produce values lazily. Generator expressions (x**2 for x in range(n)) are memory-efficient one-liners. send(value) resumes a paused generator, passing a value as the yield expression's result — enabling coroutines. Generators are foundational to asyncio.",Difficulty.hard)
        add_long(S,"Testing","Describe TDD and how to implement it with unittest.","TDD: Red (failing test) → Green (minimum code to pass) → Refactor. In unittest: subclass TestCase, write test_* methods, use assertions (assertEqual, assertRaises). Run with python -m unittest discover. Mock dependencies with unittest.mock. TDD forces clear requirements, prevents regression, and improves design.",Difficulty.hard)
        add_long(S,"File Handling","Explain context managers and how to implement a custom one.","with statement ensures proper resource cleanup, calling __enter__ and __exit__ (even on exceptions). Class-based: define __enter__ and __exit__(self,exc_type,exc_val,exc_tb). contextlib.contextmanager: generator with single yield — code before is enter, after is exit. Essential for preventing leaked file handles and locks.",Difficulty.medium)

        # Image upload (10)
        add_image(S,"OOP","Draw a UML class diagram showing inheritance between Animal, Dog, and Cat. Include attributes and methods.",Difficulty.medium)
        add_image(S,"Data Structures","Handwrite a trace of Python list append and pop operations, showing memory state after each step.",Difficulty.easy)
        add_image(S,"Algorithms","Handwrite Python binary search code and trace finding element 7 in [1,3,5,7,9,11].",Difficulty.medium)
        add_image(S,"Recursion","Write code and draw the call stack for computing factorial(4) recursively.",Difficulty.medium)
        add_image(S,"Data Structures","Handwrite a Python stack class using a list with push, pop, and is_empty methods.",Difficulty.easy)
        add_image(S,"Sorting","Write Python bubble sort and trace through sorting [5,3,8,1,2]. Show each pass.",Difficulty.medium)
        add_image(S,"OOP","Handwrite a BankAccount class with deposit, withdraw, and get_balance including error handling.",Difficulty.medium)
        add_image(S,"Graphs","Draw a directed graph with 5 nodes and handwrite its Python adjacency list representation.",Difficulty.hard)
        add_image(S,"Algorithms","Handwrite Python code to reverse a linked list in-place and trace the pointer changes.",Difficulty.hard)
        add_image(S,"Concurrency","Draw a timeline showing how asyncio manages two concurrent I/O tasks using the event loop.",Difficulty.hard)

        db.commit()
        print(f"  Done: {S}")
    else:
        print(f"  Skipping {S} (already seeded)")

    # =========================================================================
    # JAVA
    # =========================================================================
    S = "Java"
    if subject_count(S) == 0:
        print(f"Seeding {S}...")

        # MCQ (20)
        add_mcq(S,"Basics","Correct syntax for Java main method?",["public static main void","public void static main","public static void main(String[] args)","void static public main(String args)"],2,Difficulty.easy)
        add_mcq(S,"Basics","Size of an int in Java?",["2 bytes","4 bytes","8 bytes","Platform-dependent"],1,Difficulty.easy)
        add_mcq(S,"OOP","Keyword used to inherit a class in Java?",["implements","inherits","extends","super"],2,Difficulty.easy)
        add_mcq(S,"OOP","What is a Java interface?",["Class with private methods","Fully implemented class","Contract of abstract (and default/static) methods","A type of loop"],2,Difficulty.easy)
        add_mcq(S,"Basics","Which collection does NOT allow duplicates?",["ArrayList","LinkedList","HashSet","Vector"],2,Difficulty.easy)
        add_mcq(S,"Exceptions","Keyword to explicitly throw an exception?",["throw","throws","raise","error"],0,Difficulty.medium)
        add_mcq(S,"OOP","What does final on a class mean?",["Only one method","Cannot be instantiated","Cannot be subclassed","Is abstract"],2,Difficulty.medium)
        add_mcq(S,"Memory","JVM garbage collector manages?",["Stack memory","CPU scheduling","Heap memory","Thread pools"],2,Difficulty.medium)
        add_mcq(S,"Generics","What is type erasure?",["Removing types at runtime","Casting to Object at compile time","Removing generic info at compile, casting at runtime","Erasing unused variables"],2,Difficulty.medium)
        add_mcq(S,"Concurrency","Which keyword ensures thread visibility of a variable?",["synchronized","atomic","volatile","transient"],2,Difficulty.medium)
        add_mcq(S,"Streams","How to collect a Java 8 Stream into a List?",["stream.toList()","Collectors.asList()","stream.collect(Collectors.toList())","stream.gather()"],2,Difficulty.medium)
        add_mcq(S,"OOP","Design pattern ensuring only one instance exists?",["Factory","Observer","Singleton","Decorator"],2,Difficulty.medium)
        add_mcq(S,"Basics","What is autoboxing in Java?",["Converting int to String","Auto-conversion between primitives and wrapper classes","Boxing multiple values","Array allocation"],1,Difficulty.medium)
        add_mcq(S,"Concurrency","What does synchronized on a method do?",["Makes it faster","Prevents multiple threads executing it simultaneously","Runs it in new thread","Makes it static"],1,Difficulty.hard)
        add_mcq(S,"JVM","Difference between JDK, JRE, JVM?",["All the same","JVM runs; JRE=JVM+libs; JDK=JRE+dev tools","JDK runs; JVM compiles","JRE compiles"],1,Difficulty.hard)
        add_mcq(S,"Reflection","Java Reflection allows?",["Faster execution","Inspecting/modifying classes at runtime","Compiling at runtime","Securing members"],1,Difficulty.hard)
        add_mcq(S,"Streams","Difference between map and flatMap?",["No difference","map applies function; flatMap flattens nested streams","flatMap applies; map flattens","map for arrays only"],1,Difficulty.hard)
        add_mcq(S,"Memory","Stack vs heap in Java?",["Stack stores objects; heap stores primitives","Stack stores method frames/primitives; heap stores objects","Stack is slower","No difference"],1,Difficulty.hard)
        add_mcq(S,"Patterns","Pattern separating object creation from use?",["Observer","Strategy","Factory Method","Command"],2,Difficulty.hard)
        add_mcq(S,"OOP","What does the abstract keyword on a method mean?",["Method has no parameters","Method must be overridden by subclasses; has no body","Method is private","Method is final"],1,Difficulty.medium)

        # Multi-select (10)
        add_multi(S,"OOP","Valid Java access modifiers? (select all)",["public","private","protected","internal","package-private (default)"],[0,1,2,4],Difficulty.easy)
        add_multi(S,"OOP","Java interface features after Java 8? (select all)",["Abstract methods","Default methods","Static methods","Private methods (Java 9+)","Constructors"],[0,1,2,3],Difficulty.medium)
        add_multi(S,"Collections","Which implement List interface? (select all)",["ArrayList","HashSet","LinkedList","TreeMap","Vector"],[0,2,4],Difficulty.medium)
        add_multi(S,"Exceptions","Which are checked exceptions? (select all)",["IOException","NullPointerException","SQLException","ArrayIndexOutOfBoundsException","ClassNotFoundException"],[0,2,4],Difficulty.medium)
        add_multi(S,"OOP","Which OOP principles does Java support? (select all)",["Encapsulation","Multiple class inheritance","Polymorphism","Abstraction","Multiple interface implementation"],[0,2,3,4],Difficulty.medium)
        add_multi(S,"Java 8","Features introduced in Java 8? (select all)",["Lambda expressions","Streams API","Optional class","Generics","Var keyword"],[0,1,2],Difficulty.hard)
        add_multi(S,"Concurrency","Thread-safe collection classes? (select all)",["ArrayList","Vector","ConcurrentHashMap","HashTable","LinkedList"],[1,2,3],Difficulty.hard)
        add_multi(S,"Memory","JVM memory areas? (select all)",["Heap","Stack","Method Area (Metaspace)","CPU cache","Program Counter Register"],[0,1,2,4],Difficulty.hard)
        add_multi(S,"Patterns","Creational design patterns? (select all)",["Singleton","Observer","Factory Method","Abstract Factory","Strategy"],[0,2,3],Difficulty.medium)
        add_multi(S,"Generics","True statements about Java generics? (select all)",["Enforce type safety at compile time","Type info available at runtime","Generic types cannot be primitives","Wildcards use ? syntax"],[0,2,3],Difficulty.hard)

        # Short answer (15)
        add_short(S,"OOP","Difference between abstract class and interface in Java?","Abstract class: can have state, constructors, implemented methods; one per class. Interface: no state, no constructor; a class can implement many. Use abstract class for shared implementation; interface for contracts.",Difficulty.easy)
        add_short(S,"Basics","Difference between == and .equals() in Java?","== compares references for objects, values for primitives. .equals() compares content. For Strings, == may fail for non-interned objects; .equals() correctly compares characters.",Difficulty.easy)
        add_short(S,"OOP","Method overloading vs method overriding?","Overloading: same name, different parameters (compile-time polymorphism). Overriding: subclass reimplements parent's method with same signature (runtime polymorphism). @Override annotation recommended.",Difficulty.easy)
        add_short(S,"Memory","Difference between stack and heap memory?","Stack: method frames, local primitives, references; LIFO; per-thread; auto-managed; fast. Heap: all objects; shared; GC-managed; larger but slower.",Difficulty.medium)
        add_short(S,"Exceptions","Difference between checked and unchecked exceptions?","Checked (e.g. IOException): compiler enforces handling/declaration with throws. Unchecked (RuntimeException subclasses, e.g. NullPointerException): not checked at compile time.",Difficulty.medium)
        add_short(S,"Collections","Difference between ArrayList and LinkedList?","ArrayList: dynamic array, O(1) access, O(n) middle insert/delete. LinkedList: doubly linked nodes, O(n) access, O(1) head/tail insert/delete. Choose ArrayList for frequent reads, LinkedList for frequent insertions.",Difficulty.medium)
        add_short(S,"Concurrency","What is a deadlock and how can it be avoided?","Deadlock: two threads each hold a lock the other needs, causing infinite wait. Avoidance: consistent lock ordering, tryLock with timeout, or avoid nested locks.",Difficulty.medium)
        add_short(S,"Java 8","What are lambda expressions?","Anonymous functions: (params) -> expression. They implement functional interfaces (one abstract method). Used with Streams, Comparators, callbacks. JVM generates implementation at runtime via invokedynamic.",Difficulty.medium)
        add_short(S,"Generics","Purpose of wildcards in Java generics?","? extends T (upper bounded): read-only covariance — accepts T and subtypes. ? super T (lower bounded): write covariance — accepts T and supertypes. Unbounded ?: any type.",Difficulty.hard)
        add_short(S,"Reflection","What is Java Reflection and when to use it?","Reflection allows runtime inspection/modification of classes, fields, methods via java.lang.reflect. Used in frameworks (Spring DI, JUnit). Avoid in performance-critical code — slower, bypasses compiler checks.",Difficulty.hard)
        add_short(S,"JVM","Explain the JIT compiler's role.","JIT converts bytecode to native machine code at runtime, optimising hot code paths (inlining, dead code elimination). Allows Java to approach native performance for long-running applications.",Difficulty.hard)
        add_short(S,"Streams","Intermediate vs terminal operations in Streams?","Intermediate (map, filter, sorted): lazy, return a new Stream, not executed until terminal. Terminal (collect, forEach, count): trigger pipeline execution, produce result or side effect.",Difficulty.medium)
        add_short(S,"OOP","What is the Liskov Substitution Principle?","Subclass objects must be substitutable for superclass objects without altering program correctness. Subclasses extend, never weaken, parent behaviour. Violation example: Square overriding Rectangle's setWidth/setHeight.",Difficulty.hard)
        add_short(S,"Concurrency","Difference between Callable and Runnable?","Runnable: void run(), no return, no checked exceptions. Callable<V>: V call() throws Exception — returns value, can throw checked exceptions. Used with ExecutorService.submit() returning Future.",Difficulty.medium)
        add_short(S,"Patterns","Explain the Observer design pattern.","One subject, many observers. When subject changes state, all registered observers are notified via update(). Decouples subject from its dependents. Used in GUIs, event systems, MVC.",Difficulty.medium)

        # Long answer (10)
        add_long(S,"OOP","Describe Java's OOP features with examples.","Encapsulation: private fields + getters/setters. Inheritance: class Dog extends Animal — reuses Animal methods. Polymorphism: Animal a = new Dog(); a.speak() calls Dog's version at runtime. Abstraction: abstract class Shape { abstract double area(); } forces implementation. Together they produce modular, maintainable software.",Difficulty.medium)
        add_long(S,"Collections","Compare HashMap, TreeMap, LinkedHashMap.","HashMap: O(1) get/put, unordered, one null key — general caching. TreeMap: O(log n), sorted by key, no null keys — sorted navigation. LinkedHashMap: O(1), insertion-ordered — LRU caches. Backed by different structures (hash table, Red-Black tree, hash+linked list).",Difficulty.medium)
        add_long(S,"Concurrency","Explain synchronized, volatile, and java.util.concurrent.","synchronized: mutual exclusion at method/block level. volatile: visibility guarantee — no stale cached values. j.u.c: higher-level tools — ExecutorService (thread pools), ConcurrentHashMap, CountDownLatch, ReentrantLock, Atomic classes. Prefer j.u.c abstractions over raw synchronized for clarity and correctness.",Difficulty.hard)
        add_long(S,"Java 8","Explain Java Streams: filter, map, reduce, collect with examples.","Pipeline: source → intermediate ops (lazy) → terminal op. filter(Predicate): keep matching. map(Function): transform. reduce(identity, BinaryOp): fold to single value. collect(Collector): materialise (toList, groupingBy). Streams are lazy, single-use, and can be parallelised with .parallel(). Example: list.stream().filter(s->s.length()>3).map(String::toUpperCase).collect(Collectors.toList()).",Difficulty.hard)
        add_long(S,"Memory","Describe JVM GC: generational GC and G1.","Heap: Young Gen (Eden+Survivors) + Old Gen. Minor GC clears Young (fast). Objects surviving promoter to Old. Major/Full GC clears Old (slow). G1 divides heap into equal regions, collects highest-garbage regions first for predictable pauses. ZGC/Shenandoah offer near-zero pauses for large heaps. Tune with -Xmx/-Xms and GC logs.",Difficulty.hard)
        add_long(S,"Patterns","Explain SOLID principles with Java examples.","S: Single Responsibility — one reason to change. O: Open/Closed — extend via subclass, don't modify. L: Liskov — subclasses replaceable for parents. I: Interface Segregation — small focused interfaces. D: Dependency Inversion — depend on abstractions, inject via constructor. SOLID produces flexible, testable code.",Difficulty.hard)
        add_long(S,"Generics","Explain generics, bounded wildcards, and type erasure.","Generics provide compile-time type safety. PECS: Producer Extends (read), Consumer Super (write). Type erasure: generic types replaced with Object at compile time, casts inserted — no runtime type info. Cannot do new T() or instanceof List<String>. Wildcards enable flexible APIs without sacrificing type safety.",Difficulty.hard)
        add_long(S,"Exceptions","Describe Java exception handling: finally, try-with-resources, custom exceptions.","try-catch-finally: finally always runs (cleanup). try-with-resources: AutoCloseable resources auto-closed — cleaner. Custom exceptions: extend Exception (checked) or RuntimeException (unchecked), add context fields. Best practices: catch specific, never swallow silently, log with context, use domain exceptions.",Difficulty.medium)
        add_long(S,"Concurrency","Explain CompletableFuture and ForkJoinPool.","CompletableFuture supports chaining (thenApply, thenCompose, thenCombine) and error handling (exceptionally). Runs on ForkJoinPool.commonPool(). ForkJoinPool uses work-stealing — idle threads steal from busy queues, maximising CPU for recursive tasks. CompletableFuture chains enable non-blocking async pipelines.",Difficulty.hard)
        add_long(S,"OOP","Explain Java inner classes: static nested, inner, anonymous, local.","Static nested: no outer reference, helper classes (Builder). Inner: holds outer reference, event listeners. Anonymous: one-time interface implementation (pre-lambda). Local: inside method, captures effectively-final locals. Lambdas replaced most anonymous/local uses in Java 8+.",Difficulty.hard)

        # Image upload (10)
        add_image(S,"OOP","Draw UML class diagram for a banking system: Account, SavingsAccount, CurrentAccount.",Difficulty.medium)
        add_image(S,"Collections","Trace internal structure of HashMap after inserting 'apple', 'banana', 'cherry'. Show buckets and chains.",Difficulty.hard)
        add_image(S,"Algorithms","Handwrite merge sort in Java and trace sorting [8,3,5,1,4,2]. Show divide and merge steps.",Difficulty.hard)
        add_image(S,"Concurrency","Draw thread lifecycle: NEW, RUNNABLE, BLOCKED, WAITING, TIMED_WAITING, TERMINATED.",Difficulty.medium)
        add_image(S,"Patterns","Handwrite thread-safe Singleton (double-checked locking) and annotate each section.",Difficulty.medium)
        add_image(S,"Memory","Draw JVM memory: Heap (Eden, Survivor, Old Gen), Stack, Method Area, PC Register.",Difficulty.hard)
        add_image(S,"OOP","Handwrite Observer pattern: WeatherStation subject + two concrete observers.",Difficulty.hard)
        add_image(S,"Streams","Write a Java Stream pipeline filtering even numbers, squaring them, collecting to List. Annotate each step.",Difficulty.medium)
        add_image(S,"Generics","Handwrite a generic Pair<A,B> class in Java and show usage with type inference.",Difficulty.medium)
        add_image(S,"Recursion","Handwrite Tower of Hanoi (3 disks) and draw the full call stack.",Difficulty.hard)

        db.commit()
        print(f"  Done: {S}")
    else:
        print(f"  Skipping {S} (already seeded)")

    # =========================================================================
    # COMPUTER NETWORKS
    # =========================================================================
    S = "Computer Networks"
    if subject_count(S) == 0:
        print(f"Seeding {S}...")

        # MCQ (20)
        add_mcq(S,"OSI Model","How many layers does the OSI model have?",["5","6","7","8"],2,Difficulty.easy)
        add_mcq(S,"OSI Model","Which OSI layer is responsible for routing?",["Data Link","Transport","Network","Session"],2,Difficulty.easy)
        add_mcq(S,"Protocols","HTTP stands for?",["HyperText Transfer Protocol","HyperText Transmission Protocol","High Transfer Text Protocol","Host Text Transfer Protocol"],0,Difficulty.easy)
        add_mcq(S,"Addressing","Size of an IPv4 address?",["16 bits","32 bits","64 bits","128 bits"],1,Difficulty.easy)
        add_mcq(S,"Protocols","Protocol used to assign IP addresses dynamically?",["DNS","FTP","DHCP","ARP"],2,Difficulty.easy)
        add_mcq(S,"Transport","Main difference between TCP and UDP?",["TCP is faster","UDP is reliable","TCP is connection-oriented/reliable; UDP is connectionless","UDP uses more bandwidth"],2,Difficulty.medium)
        add_mcq(S,"Addressing","Range of Class C IP addresses?",["0–127","128–191","192–223","224–255"],2,Difficulty.medium)
        add_mcq(S,"Routing","Routing algorithm used by OSPF?",["Distance Vector","Bellman-Ford","Link State (Dijkstra)","Flooding"],2,Difficulty.medium)
        add_mcq(S,"Security","What does SSL/TLS provide?",["Faster transmission","Data compression","Encrypted authenticated communication","IP translation"],2,Difficulty.medium)
        add_mcq(S,"Protocols","Default port for HTTPS?",["80","21","443","8080"],2,Difficulty.medium)
        add_mcq(S,"OSI Model","Which layer handles error detection using CRC?",["Physical","Data Link","Network","Transport"],1,Difficulty.medium)
        add_mcq(S,"Addressing","NAT stands for?",["Network Address Translation","Node Allocation Table","Network Access Terminal","Node Address Transfer"],0,Difficulty.medium)
        add_mcq(S,"Wireless","Standard defining Wi-Fi?",["IEEE 802.3","IEEE 802.11","IEEE 802.1Q","IEEE 802.15"],1,Difficulty.medium)
        add_mcq(S,"Transport","TCP three-way handshake sequence?",["SYN → ACK → SYN-ACK","SYN → SYN-ACK → ACK","ACK → SYN → SYN-ACK","SYN-ACK → SYN → ACK"],1,Difficulty.hard)
        add_mcq(S,"Congestion","TCP congestion control mechanisms?",["Sliding window only","Fast retransmit only","Slow Start + Congestion Avoidance + Fast Recovery","Random Early Detection only"],2,Difficulty.hard)
        add_mcq(S,"Routing","Difference between RIP and OSPF?",["No difference","RIP is link-state; OSPF is distance-vector","RIP is distance-vector with hop count; OSPF is link-state with Dijkstra","RIP is faster for large networks"],2,Difficulty.hard)
        add_mcq(S,"Security","What does a firewall primarily do?",["Speeds up network","Monitors/controls traffic based on security rules","Assigns IPs","Provides wireless access"],1,Difficulty.hard)
        add_mcq(S,"Protocols","ARP resolves?",["Domain names to IPs","IPs to MAC addresses","MACs to IPs","IPs to hostnames"],1,Difficulty.hard)
        add_mcq(S,"Addressing","Usable hosts in a /24 subnet?",["254","256","255","253"],0,Difficulty.hard)
        add_mcq(S,"Application","Purpose of DNS?",["Encrypts data","Translates domain names to IPs","Assigns dynamic IPs","Routes packets"],1,Difficulty.medium)

        # Multi-select (10)
        add_multi(S,"OSI Model","Layers present in the OSI model? (select all)",["Physical","Session","Presentation","Compilation","Transport"],[0,1,2,4],Difficulty.easy)
        add_multi(S,"Transport","Features of TCP? (select all)",["Connection-oriented","Reliable delivery","No error checking","Flow control","Congestion control"],[0,1,3,4],Difficulty.medium)
        add_multi(S,"Protocols","Protocols at Application layer? (select all)",["HTTP","SMTP","IP","FTP","ICMP"],[0,1,3],Difficulty.medium)
        add_multi(S,"Security","Common network security threats? (select all)",["Man-in-the-Middle","DDoS","SQL Injection","ARP Spoofing","Defragmentation"],[0,1,2,3],Difficulty.medium)
        add_multi(S,"Addressing","Valid private IP ranges (RFC 1918)? (select all)",["10.0.0.0/8","172.16.0.0/12","192.168.0.0/16","8.8.8.0/24","100.64.0.0/10"],[0,1,2],Difficulty.hard)
        add_multi(S,"Routing","Routing algorithms? (select all)",["Dijkstra","Bellman-Ford","Merge Sort","Flooding","Distance Vector"],[0,1,3,4],Difficulty.medium)
        add_multi(S,"Wireless","Frequency bands used by IEEE 802.11? (select all)",["2.4 GHz","5 GHz","6 GHz (Wi-Fi 6E)","10 GHz","60 GHz (WiGig)"],[0,1,2,4],Difficulty.hard)
        add_multi(S,"Protocols","Which protocols use UDP as transport? (select all)",["DNS (primarily)","TFTP","HTTP","VoIP","FTP"],[0,1,3],Difficulty.hard)
        add_multi(S,"OSI Model","Functions of the Data Link layer? (select all)",["Framing","Error detection (CRC)","Routing","MAC addressing","Encryption"],[0,1,3],Difficulty.medium)
        add_multi(S,"Security","Components of PKI? (select all)",["Certificate Authority (CA)","Digital certificates","ARP table","Certificate Revocation List","Private keys"],[0,1,3,4],Difficulty.hard)

        # Short answer (15)
        add_short(S,"OSI Model","Difference between OSI model and TCP/IP model?","OSI has 7 layers (reference model). TCP/IP has 4 layers (actual internet implementation): Network Access, Internet, Transport, Application.",Difficulty.easy)
        add_short(S,"Addressing","What is subnetting and why is it used?","Subnetting divides a network into smaller subnetworks using a subnet mask. Benefits: efficient IP utilisation, smaller broadcast domains, improved security via isolation.",Difficulty.medium)
        add_short(S,"Transport","Explain the TCP three-way handshake.","1. Client sends SYN. 2. Server replies SYN-ACK. 3. Client sends ACK. Connection established; data transfer begins.",Difficulty.easy)
        add_short(S,"Routing","Difference between static and dynamic routing?","Static: manually configured, simple, not adaptive. Dynamic: routers exchange info via protocols (RIP, OSPF, BGP), automatically compute paths, adaptive to failures but has overhead.",Difficulty.medium)
        add_short(S,"Protocols","Difference between HTTP and HTTPS?","HTTP: plaintext on port 80. HTTPS: SSL/TLS encrypted on port 443 — provides confidentiality, integrity, authentication. Prevents eavesdropping and MITM attacks.",Difficulty.easy)
        add_short(S,"Addressing","Purpose of ARP?","ARP maps IP addresses to MAC addresses within a LAN. Host broadcasts ARP request for destination IP; device with that IP replies with its MAC.",Difficulty.medium)
        add_short(S,"OSI Model","Role of the Transport layer?","Provides end-to-end communication, segmentation, flow control, error handling, and port-based multiplexing. Main protocols: TCP (reliable) and UDP (best-effort).",Difficulty.medium)
        add_short(S,"Security","What is a man-in-the-middle attack?","Attacker intercepts communication between two parties, reading or altering messages without detection. Mitigated by HTTPS/TLS, certificate validation, and mutual authentication.",Difficulty.medium)
        add_short(S,"Congestion","What is TCP slow start?","Slow start begins with cwnd=1 MSS, doubling each RTT until ssthresh, then switches to linear growth (congestion avoidance). Prevents overwhelming the network at connection start.",Difficulty.hard)
        add_short(S,"Application","How does DNS resolution work step-by-step?","1. Browser cache. 2. OS resolver cache. 3. Recursive resolver (ISP). 4. Root nameserver. 5. TLD nameserver. 6. Authoritative nameserver returns IP. 7. Resolver caches and returns IP to client.",Difficulty.medium)
        add_short(S,"Security","What is a DDoS attack and how can it be mitigated?","DDoS floods a server with traffic from many sources, exhausting resources. Mitigations: rate limiting, traffic scrubbing (CDN/Anycast), IP blacklisting, SYN cookies, ISP upstream filtering.",Difficulty.hard)
        add_short(S,"Wireless","What is CSMA/CA and why used in Wi-Fi?","CSMA/CA (Collision Avoidance): nodes wait and use random backoff before transmitting. Used in Wi-Fi because nodes cannot detect collisions while transmitting (unlike wired CSMA/CD).",Difficulty.hard)
        add_short(S,"Routing","What is BGP?","BGP (Border Gateway Protocol) is the inter-domain routing protocol of the internet, exchanging routing information between Autonomous Systems using path-vector algorithm. The 'glue' of the internet.",Difficulty.hard)
        add_short(S,"OSI Model","What does the Physical layer do?","Transmits raw bits over a physical medium (cable, fibre, radio). Defines electrical/optical/mechanical specs, bit encoding, signal modulation, and data rate. No framing or addressing.",Difficulty.easy)
        add_short(S,"Transport","What is multiplexing in TCP/UDP?","Multiplexing lets multiple apps share one network connection using port numbers. The Transport layer combines data from multiple sockets for transmission; the receiver demultiplexes by port to deliver to the correct app.",Difficulty.medium)

        # Long answer (10)
        add_long(S,"OSI Model","Explain all 7 OSI layers, their functions, and an example protocol for each.","Physical: bit transmission (Ethernet cables). Data Link: framing, MAC, CRC (Ethernet, Wi-Fi). Network: IP routing (IP, ICMP). Transport: end-to-end delivery (TCP, UDP). Session: session management (NetBIOS). Presentation: formatting, encryption (SSL). Application: user services (HTTP, FTP, DNS). Each layer serves the layer above and uses the layer below via well-defined interfaces.",Difficulty.medium)
        add_long(S,"Transport","Compare TCP and UDP. Describe TCP's reliability mechanisms.","TCP: connection-oriented, reliable, ordered, flow+congestion controlled. Use for web, email, file transfer. UDP: connectionless, unreliable, low latency. Use for DNS, VoIP, gaming. TCP reliability: sequence numbers, ACKs, retransmission on timeout, sliding window, checksums, 3-way handshake.",Difficulty.medium)
        add_long(S,"Routing","How does OSPF (link-state) work? Compare with RIP (distance-vector).","Link-state: each router floods LSAs to all routers, building a full topology. Each runs Dijkstra independently. OSPF adds areas, DR/BDR, supports VLSM. Distance-vector: share routing tables with neighbours, Bellman-Ford. RIP: hop count metric (max 15), slow convergence, count-to-infinity. OSPF scales better and converges faster.",Difficulty.hard)
        add_long(S,"Security","Describe the TLS handshake and how it provides security.","1. Client Hello (ciphers, random). 2. Server Hello + certificate. 3. Client verifies cert. 4. Key exchange (ECDHE for forward secrecy). 5. Session keys derived. 6. Finished messages (MAC). Data encrypted with symmetric key (AES). Provides: confidentiality, integrity (HMAC), authentication. TLS 1.3: 1-RTT, mandatory forward secrecy.",Difficulty.hard)
        add_long(S,"Addressing","Explain IPv4 vs IPv6 and transition mechanisms.","IPv4: 32-bit, ~4.3B addresses, NAT for scarcity. IPv6: 128-bit, 3.4×10^38 addresses, no NAT, SLAAC, mandatory IPSec, simplified header, multicast. Transition: dual stack, tunnelling (6to4, Teredo), NAT64/DNS64. IPv6 adoption growing but IPv4 persists via NAT.",Difficulty.hard)
        add_long(S,"Congestion","Explain TCP congestion control: Slow Start, Congestion Avoidance, Fast Retransmit, Fast Recovery.","Slow Start: cwnd doubles per RTT until ssthresh. Congestion Avoidance: cwnd +1 MSS per RTT. Timeout: ssthresh=cwnd/2, cwnd=1 (restart). Fast Retransmit: 3 duplicate ACKs → immediate retransmit. Fast Recovery: ssthresh=cwnd/2, cwnd=ssthresh+3, skip Slow Start. CUBIC and BBR are modern high-bandwidth alternatives.",Difficulty.hard)
        add_long(S,"Wireless","Explain IEEE 802.11 Wi-Fi: CSMA/CA, WPA3, and MIMO.","CSMA/CA: wait DIFS + random backoff, optional RTS/CTS. Security evolution: WEP (broken) → WPA → WPA2 (AES-CCMP) → WPA3 (SAE, forward secrecy). MIMO: multiple antennas transmit simultaneously (spatial multiplexing). 802.11ax (Wi-Fi 6) adds OFDMA, MU-MIMO, BSS coloring for dense deployments.",Difficulty.hard)
        add_long(S,"Application","Describe HTTP/1.1, HTTP/2, and HTTP/3 differences and improvements.","HTTP/1.1: text-based, one request per connection, head-of-line blocking. HTTP/2: binary, multiplexed streams, HPACK header compression, server push. HTTP/3: QUIC (UDP), eliminates TCP HOL blocking, 0-RTT handshake, built-in TLS 1.3. Each generation reduces latency and improves throughput for web applications.",Difficulty.hard)
        add_long(S,"OSI Model","Explain the Data Link layer: framing, error detection, MAC, switches vs hubs.","Framing: wraps IP packets with header/trailer. Error detection: CRC appended; receiver recomputes, discards corrupt frames. MAC: 48-bit hardware addresses; ARP resolves IP→MAC. Switch: Layer 2, learns MAC-to-port table, forwards only to correct port. Hub: Layer 1, broadcasts to all ports. Switches replaced hubs for efficiency and security.",Difficulty.medium)
        add_long(S,"Security","Explain firewalls, IDS/IPS, VPNs, and DMZ architecture.","Firewall: filters by IP/port/protocol; stateful tracks connection state. IDS: monitors, alerts on suspicious traffic (signature/anomaly-based). IPS: IDS + active blocking. VPN: encrypted tunnel (IPSec, WireGuard) for secure remote access. DMZ: segment between two firewalls hosting public-facing servers — limits blast radius if compromised.",Difficulty.hard)

        # Image upload (10)
        add_image(S,"OSI Model","Draw the 7-layer OSI model and label each layer with its function and an example protocol.",Difficulty.easy)
        add_image(S,"Transport","Draw the TCP three-way handshake timeline between client and server.",Difficulty.easy)
        add_image(S,"Addressing","Divide 192.168.10.0/24 into 4 subnets. Show network address, broadcast, and host range for each.",Difficulty.medium)
        add_image(S,"Routing","Draw 6 routers and trace Dijkstra's shortest path from Router A to Router F.",Difficulty.hard)
        add_image(S,"Security","Draw a network topology with DMZ, web server, internal firewall, external firewall, and internet.",Difficulty.medium)
        add_image(S,"Protocols","Draw the HTTP request-response cycle: DNS resolution, TCP connection, HTTP request/response.",Difficulty.medium)
        add_image(S,"OSI Model","Draw data encapsulation from Application to Physical layer, labeling each PDU.",Difficulty.medium)
        add_image(S,"Congestion","Draw TCP congestion window over time: Slow Start, Congestion Avoidance, packet loss, Fast Recovery.",Difficulty.hard)
        add_image(S,"Routing","Draw and compare distance-vector vs link-state routing with topology and update propagation.",Difficulty.hard)
        add_image(S,"Security","Sketch TLS handshake sequence diagram between browser and server.",Difficulty.hard)

        db.commit()
        print(f"  Done: {S}")
    else:
        print(f"  Skipping {S} (already seeded)")

    # =========================================================================
    # DBMS
    # =========================================================================
    S = "DBMS"
    if subject_count(S) == 0:
        print(f"Seeding {S}...")

        # MCQ (20)
        add_mcq(S,"Basics","DBMS stands for?",["Data Building Management System","Database Management System","Data Batch Management Service","Distributed Backup Management System"],1,Difficulty.easy)
        add_mcq(S,"SQL","SQL command to retrieve data?",["INSERT","UPDATE","SELECT","DELETE"],2,Difficulty.easy)
        add_mcq(S,"SQL","SQL clause to filter rows?",["ORDER BY","GROUP BY","WHERE","HAVING"],2,Difficulty.easy)
        add_mcq(S,"Keys","What is a primary key?",["Foreign reference to another table","A key that can be null","A column uniquely identifying each row","A key shared by multiple tables"],2,Difficulty.easy)
        add_mcq(S,"Normalization","1NF requires?",["No duplicate columns","Atomic values, no repeating groups","No partial dependency","No transitive dependency"],1,Difficulty.easy)
        add_mcq(S,"Transactions","ACID stands for?",["Atomicity, Consistency, Integrity, Durability","Atomicity, Consistency, Isolation, Durability","Access, Consistency, Isolation, Data","Atomic, Commit, Integrity, Delete"],1,Difficulty.medium)
        add_mcq(S,"SQL","JOIN returning all rows from both tables with NULLs where no match?",["INNER JOIN","LEFT JOIN","RIGHT JOIN","FULL OUTER JOIN"],3,Difficulty.medium)
        add_mcq(S,"Normalization","Normal form eliminating transitive dependencies?",["1NF","2NF","3NF","BCNF"],2,Difficulty.medium)
        add_mcq(S,"Indexing","Time complexity of a B-tree lookup?",["O(1)","O(log n)","O(n)","O(n log n)"],1,Difficulty.medium)
        add_mcq(S,"Concurrency","What is a deadlock in DBMS?",["Query that never returns","Two transactions waiting for each other's locks","Table with no PK","Corrupted index"],1,Difficulty.medium)
        add_mcq(S,"ER Model","Diamond shape in ER diagram represents?",["Entity","Attribute","Relationship","Key attribute"],2,Difficulty.medium)
        add_mcq(S,"Keys","What is a foreign key?",["Duplicate primary key","References PK of another table","Nullable key","Composite primary key"],1,Difficulty.medium)
        add_mcq(S,"SQL","What does GROUP BY do?",["Sorts rows","Filters rows","Groups rows for aggregate functions","Joins tables"],2,Difficulty.medium)
        add_mcq(S,"Transactions","Isolation level preventing dirty reads but allowing non-repeatable reads?",["Read Uncommitted","Read Committed","Repeatable Read","Serializable"],1,Difficulty.hard)
        add_mcq(S,"Indexing","Data structure most commonly used for DB indexes?",["Hash table","B+ tree","AVL tree","Skip list"],1,Difficulty.hard)
        add_mcq(S,"Normalization","BCNF's constraint beyond 3NF?",["No null values","Every determinant must be a candidate key","No multi-valued dependencies","No join dependencies"],1,Difficulty.hard)
        add_mcq(S,"Query Processing","What does a query optimiser do?",["Caches queries","Transforms query into efficient execution plan","Checks SQL syntax","Maintains indexes"],1,Difficulty.hard)
        add_mcq(S,"NoSQL","BASE stands for?",["Basic Availability, Soft state, Eventual consistency","Balanced Atomicity, Strong Execution","Binary Access, Secure Encoding","Batch Atomicity, Stable Events"],0,Difficulty.hard)
        add_mcq(S,"Transactions","Concurrency control using timestamps?",["Two-phase locking","Timestamp ordering","MVCC","Snapshot isolation"],1,Difficulty.hard)
        add_mcq(S,"SQL","Difference between DELETE and TRUNCATE?",["No difference","DELETE is DDL; TRUNCATE is DML","DELETE is DML (rollback-able); TRUNCATE is DDL (faster, no rollback)","TRUNCATE removes structure"],2,Difficulty.hard)

        # Multi-select (10)
        add_multi(S,"SQL","Valid SQL aggregate functions? (select all)",["COUNT","SUM","TRIM","AVG","MAX"],[0,1,3,4],Difficulty.easy)
        add_multi(S,"Keys","Types of keys in relational databases? (select all)",["Primary key","Foreign key","Candidate key","Super key","Meta key"],[0,1,2,3],Difficulty.medium)
        add_multi(S,"Normalization","Anomalies normalization helps avoid? (select all)",["Insertion anomaly","Update anomaly","Deletion anomaly","Retrieval anomaly"],[0,1,2],Difficulty.medium)
        add_multi(S,"Transactions","ACID properties? (select all)",["Atomicity","Consistency","Isolation","Durability","Availability"],[0,1,2,3],Difficulty.medium)
        add_multi(S,"SQL","DML statements? (select all)",["SELECT","INSERT","UPDATE","DELETE","DROP"],[0,1,2,3],Difficulty.medium)
        add_multi(S,"Indexing","Types of database indexes? (select all)",["Clustered index","Non-clustered index","Bitmap index","Foreign index","Full-text index"],[0,1,2,4],Difficulty.hard)
        add_multi(S,"Concurrency","Valid concurrency control techniques? (select all)",["Two-phase locking","Timestamp ordering","MVCC","Random scheduling","Snapshot isolation"],[0,1,2,4],Difficulty.hard)
        add_multi(S,"NoSQL","Categories of NoSQL databases? (select all)",["Document stores","Key-value stores","Column-family stores","Relational stores","Graph databases"],[0,1,2,4],Difficulty.medium)
        add_multi(S,"SQL","Valid SQL JOIN types? (select all)",["INNER JOIN","LEFT JOIN","RIGHT JOIN","FULL OUTER JOIN","DIAGONAL JOIN"],[0,1,2,3],Difficulty.easy)
        add_multi(S,"ER Model","Valid ER diagram elements? (select all)",["Entity","Attribute","Relationship","Method","Cardinality"],[0,1,2,4],Difficulty.medium)

        # Short answer (15)
        add_short(S,"Basics","Difference between a DBMS and a file system?","DBMS: structured storage, query language, ACID transactions, concurrency control, security. File system: unstructured files, no querying, no concurrency control, no integrity constraints.",Difficulty.easy)
        add_short(S,"SQL","Difference between WHERE and HAVING?","WHERE filters rows before grouping (individual rows). HAVING filters groups after GROUP BY (aggregated results).",Difficulty.easy)
        add_short(S,"Keys","Difference between primary key and foreign key?","Primary key: uniquely identifies each row in its table, cannot be null/duplicate. Foreign key: references a PK in another table, enforcing referential integrity.",Difficulty.easy)
        add_short(S,"Transactions","Explain ACID properties.","Atomicity: all-or-nothing. Consistency: DB moves between valid states. Isolation: concurrent transactions appear serial. Durability: committed data survives crashes.",Difficulty.medium)
        add_short(S,"Normalization","What is data redundancy and why is it a problem?","Redundancy: same data stored in multiple places. Causes insert/update/delete anomalies, inconsistency, and wasted storage. Normalization eliminates it.",Difficulty.medium)
        add_short(S,"SQL","Difference between INNER JOIN and LEFT JOIN?","INNER JOIN: only matching rows from both tables. LEFT JOIN: all left rows + matching right rows (NULLs for non-matches).",Difficulty.medium)
        add_short(S,"Indexing","What is a B+ tree index and why is it preferred?","B+ tree: balanced tree with data only in linked leaf nodes. O(log n) point queries; efficient range queries via leaf traversal. Predictable performance.",Difficulty.hard)
        add_short(S,"Normalization","Difference between 2NF and 3NF?","2NF: eliminate partial dependencies (non-key attr depending on part of composite key). 3NF: eliminate transitive dependencies (non-key attr depending on another non-key attr).",Difficulty.medium)
        add_short(S,"Concurrency","What is a dirty read and what prevents it?","Dirty read: reading uncommitted data from another transaction that may later roll back. Prevented by Read Committed isolation level.",Difficulty.hard)
        add_short(S,"SQL","What is a subquery? Give an example.","A query nested inside another SQL statement. Example: SELECT name FROM employees WHERE dept_id = (SELECT id FROM departments WHERE name='HR').",Difficulty.medium)
        add_short(S,"ER Model","What is cardinality in an ER diagram?","The numerical relationship between entities: 1:1, 1:N, or M:N. Determines table structure (M:N requires a junction table).",Difficulty.medium)
        add_short(S,"Indexing","Trade-offs of adding indexes?","Indexes speed up SELECTs but slow INSERT/UPDATE/DELETE (index must update) and consume disk space. Over-indexing degrades write performance.",Difficulty.hard)
        add_short(S,"Transactions","What is two-phase locking (2PL)?","2PL: Growing phase (only acquire locks) then Shrinking phase (only release locks). Guarantees serializability.",Difficulty.hard)
        add_short(S,"NoSQL","When to choose NoSQL over relational?","NoSQL: unstructured/schema-less data, horizontal scaling, high throughput, simple access patterns. RDBMS: complex queries, strong consistency, well-defined schemas.",Difficulty.hard)
        add_short(S,"SQL","What does the DISTINCT keyword do?","DISTINCT removes duplicate rows from a result set. Example: SELECT DISTINCT city FROM customers — returns each city once.",Difficulty.easy)

        # Long answer (10)
        add_long(S,"Normalization","Explain normalization from 1NF to BCNF with examples.","1NF: atomic values, no repeating groups. 2NF: remove partial dependencies (non-key attr depending on part of composite key). 3NF: remove transitive dependencies (non-key → non-key). BCNF: every determinant must be a candidate key — stricter than 3NF. Each step decomposes tables to eliminate anomalies.",Difficulty.medium)
        add_long(S,"Transactions","Describe ACID, isolation levels, and concurrency anomalies.","ACID ensures correctness. Anomalies: dirty read (uncommitted data), non-repeatable read (value changes between reads), phantom read (new rows appear), lost update. Isolation levels from weakest to strongest: Read Uncommitted, Read Committed, Repeatable Read, Serializable. Higher isolation = lower concurrency. 2PL and MVCC implement isolation.",Difficulty.hard)
        add_long(S,"SQL","Explain SQL joins: INNER, LEFT, RIGHT, FULL OUTER, CROSS, SELF.","INNER: matching rows only. LEFT: all left + matching right (NULLs). RIGHT: all right + matching left. FULL OUTER: all rows, NULLs where no match. CROSS: Cartesian product. SELF: table joined to itself (hierarchical data, e.g. employee → manager). Choosing correctly determines result completeness.",Difficulty.medium)
        add_long(S,"Indexing","Explain B+ tree indexes: structure, point queries, range queries, clustered vs non-clustered.","B+ tree: internal nodes navigate, leaf nodes hold (key, pointer) linked in doubly linked list. Point: O(log n) tree traversal. Range: find start, scan leaf list. Clustered: leaf nodes contain data rows (one per table). Non-clustered: leaf nodes hold row pointers (many per table). Fill factor controls page density.",Difficulty.hard)
        add_long(S,"ER Model","Describe the ER model and conversion to relational tables.","Entity: real-world object. Attribute: property (underline key attr). Relationship: association. Cardinality: 1:1 (FK in either), 1:N (FK on N side), M:N (junction table). Weak entity: depends on owner. Converting: each entity → table, M:N → junction table, 1:N → FK in child table.",Difficulty.medium)
        add_long(S,"Query Processing","Describe how a DBMS processes a SQL query.","1. Parsing: SQL → parse tree (syntax + semantic checks). 2. Rewrite: push selections down, merge projections. 3. Plan generation: enumerate join orders and access paths. 4. Cost estimation: use statistics (table sizes, histograms). 5. Optimiser picks lowest-cost plan. 6. Execution engine runs plan page-by-page via buffer pool. Fresh statistics (ANALYZE) are critical.",Difficulty.hard)
        add_long(S,"Normalization","Explain functional dependencies and Armstrong's axioms.","FD X→Y: knowing X uniquely determines Y. Armstrong's axioms: Reflexivity (Y⊆X → X→Y), Augmentation (X→Y → XZ→YZ), Transitivity (X→Y, Y→Z → X→Z). Derived rules: Union, Decomposition. Closure X+ = all attributes determined by X. Candidate keys: minimal set with closure = all attributes. Normal forms are defined by which FDs are allowed.",Difficulty.hard)
        add_long(S,"NoSQL","Compare RDBMS vs NoSQL and explain CAP theorem.","RDBMS: strong schema, ACID, SQL, vertical scaling, complex queries. NoSQL: flexible schema, horizontal scaling, eventual consistency, simple access. CAP: distributed systems can guarantee at most 2 of Consistency, Availability, Partition Tolerance. Systems choose CP (HBase, MongoDB) or AP (Cassandra, DynamoDB). BASE vs ACID trade-off drives NoSQL design.",Difficulty.hard)
        add_long(S,"Concurrency","Explain MVCC and how it differs from two-phase locking.","MVCC: multiple data versions. Readers read a consistent snapshot without blocking writers; writers create new versions without blocking readers. High concurrency. 2PL: strict locking — readers may block writers and vice versa. MVCC requires GC of old versions (PostgreSQL VACUUM). PostgreSQL, Oracle, InnoDB all use MVCC.",Difficulty.hard)
        add_long(S,"SQL","Explain window functions. How do they differ from GROUP BY?","Window functions compute over a sliding window without collapsing rows. Syntax: FUNC() OVER (PARTITION BY col ORDER BY col ROWS frame). Examples: ROW_NUMBER(), RANK(), SUM() for running totals, LAG()/LEAD() for adjacent rows, moving AVG(). GROUP BY collapses to one row per group; window functions add a computed column while keeping all rows. Essential for analytics.",Difficulty.hard)

        # Image upload (10)
        add_image(S,"ER Model","Draw an ER diagram for a university: Student, Course, Instructor, Department. Show relationships and cardinalities.",Difficulty.medium)
        add_image(S,"Normalization","Normalize StudentID, StudentName, CourseID, CourseName, InstructorID, InstructorName to 3NF. Show each step.",Difficulty.hard)
        add_image(S,"SQL","Write SQL queries to: (a) find the second highest salary, (b) employees above department average, (c) departments with >5 employees.",Difficulty.hard)
        add_image(S,"Indexing","Draw a B+ tree of order 3 after inserting: 10, 20, 5, 6, 12, 30, 7, 17. Show all splits.",Difficulty.hard)
        add_image(S,"Transactions","Draw a schedule with T1 and T2. Show a non-serializable schedule and the 2PL lock table for the serializable version.",Difficulty.hard)
        add_image(S,"SQL","Write a query with JOIN, GROUP BY, HAVING, ORDER BY to find the top 3 departments by average salary (min 3 employees).",Difficulty.medium)
        add_image(S,"ER Model","Convert to relational schema: Library has Books and Members. Members borrow Books (M:N). Include all attributes and constraints.",Difficulty.medium)
        add_image(S,"Normalization","Identify functional dependencies in a given table, determine the highest normal form, and decompose to BCNF.",Difficulty.hard)
        add_image(S,"Query Processing","Draw the query execution plan for: SELECT dept, AVG(salary) FROM employees WHERE salary>50000 GROUP BY dept HAVING AVG(salary)>70000.",Difficulty.hard)
        add_image(S,"SQL","Write SQL to create an e-commerce schema: Customer, Product, Order, OrderItem with PK, FK, NOT NULL, and CHECK constraints.",Difficulty.medium)

        db.commit()
        print(f"  Done: {S}")
    else:
        print(f"  Skipping {S} (already seeded)")

    # Summary
    print("\nQuestion bank summary:")
    for subj in ["Python", "Java", "Computer Networks", "DBMS"]:
        count = db.query(Question).filter(Question.subject == subj).count()
        print(f"  {subj}: {count} questions")

finally:
    db.close()

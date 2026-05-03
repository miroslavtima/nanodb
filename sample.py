from nanopydb import NanoConnection
from nanopydb.errors import DatabaseAlreadyExistsError

conn = NanoConnection(data_dir='./sample_data')

# Create database (skip if already exists from a previous run)
try:
    conn.execute("CREATE DATABASE school")
except DatabaseAlreadyExistsError:
    pass

conn.execute("USE school")

# ── Create tables ──────────────────────────────────────────────────────────────

conn.execute("DROP TABLE IF EXISTS enrollments")
conn.execute("DROP TABLE IF EXISTS students")
conn.execute("DROP TABLE IF EXISTS courses")

conn.execute("""
    CREATE TABLE students (
        id       INT,
        name     VARCHAR(255),
        age      INT,
        grade    FLOAT
    )
""")

conn.execute("""
    CREATE TABLE courses (
        id    INT,
        title VARCHAR(255),
        slots INT
    )
""")

conn.execute("""
    CREATE TABLE enrollments (
        student_id INT,
        course_id  INT
    )
""")

# ── Insert students ────────────────────────────────────────────────────────────

students = [
    (1, 'Alice',   20, 9.2),
    (2, 'Bob',     22, 6.8),
    (3, 'Carol',   21, 8.5),
    (4, 'David',   23, 7.1),
    (5, 'Eve',     20, 9.7),
    (6, 'Frank',   24, 5.5),
    (7, 'Grace',   22, 8.0),
    (8, 'Heidi',   21, 7.4),
]

for sid, name, age, grade in students:
    conn.execute(f"INSERT INTO students VALUES ({sid}, '{name}', {age}, {grade})")

# ── Insert courses ─────────────────────────────────────────────────────────────

courses = [
    (1, 'Mathematics',       30),
    (2, 'Computer Science',  25),
    (3, 'Physics',           20),
    (4, 'Literature',        35),
]

for cid, title, slots in courses:
    conn.execute(f"INSERT INTO courses VALUES ({cid}, '{title}', {slots})")

# ── Insert enrollments ─────────────────────────────────────────────────────────

enrollments = [
    (1, 1), (1, 2),
    (2, 2), (2, 4),
    (3, 1), (3, 3),
    (4, 4),
    (5, 1), (5, 2), (5, 3),
    (6, 4),
    (7, 2), (7, 3),
    (8, 1),
]

for sid, cid in enrollments:
    conn.execute(f"INSERT INTO enrollments VALUES ({sid}, {cid})")

# ── Run queries ────────────────────────────────────────────────────────────────

print("=" * 55)
print("  NanoPyDB sample")
print("=" * 55)

# All students
print("\n-- All students --")
rows = conn.execute("SELECT * FROM students")
for r in rows:
    print(f"  [{r['id']}] {r['name']:<8}  age={r['age']}  grade={r['grade']}")

# Top students (grade >= 8.5)
print("\n-- Top students (grade >= 8.5) --")
rows = conn.execute("SELECT * FROM students WHERE grade >= 8.5 ORDER BY grade DESC")
for r in rows:
    print(f"  {r['name']:<8}  {r['grade']}")

# Youngest students
print("\n-- 3 youngest students --")
rows = conn.execute("SELECT * FROM students ORDER BY age ASC LIMIT 3")
for r in rows:
    print(f"  {r['name']:<8}  age={r['age']}")

# All courses
print("\n-- All courses --")
rows = conn.execute("SELECT * FROM courses")
for r in rows:
    print(f"  [{r['id']}] {r['title']:<22}  slots={r['slots']}")

# Enrollments for student 5
print("\n-- Courses that student 5 (Eve) is enrolled in --")
rows = conn.execute("SELECT * FROM enrollments WHERE student_id = 5")
for r in rows:
    print(f"  course_id={r['course_id']}")

# Update a grade
print("\n-- Updating Bob's grade from 6.8 to 7.5 --")
conn.execute("UPDATE students SET grade = 7.5 WHERE id = 2")
rows = conn.execute("SELECT * FROM students WHERE id = 2")
print(f"  Bob's new grade: {rows[0]['grade']}")

# Delete a student
print("\n-- Removing Frank (id=6) from students --")
conn.execute("DELETE FROM students WHERE id = 6")
conn.execute("DELETE FROM enrollments WHERE student_id = 6")
rows = conn.execute("SELECT * FROM students")
print(f"  Students remaining: {len(rows)}")

# Students older than 21
print("\n-- Students older than 21 --")
rows = conn.execute("SELECT * FROM students WHERE age > 21 ORDER BY name ASC")
for r in rows:
    print(f"  {r['name']:<8}  age={r['age']}")

print("\nData is saved in ./sample_data/  — re-run to see persistence.\n")

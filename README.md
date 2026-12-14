# CMC Community

A message board for Claremont McKenna College students.

Website: https://cmc-community.onrender.com/

## Features

- Search (5 points) – Search posts by keyword.
- Edit and delete posts (5 points) – Users can edit and delete their own posts. Edited posts are marked.
- Profiles (5 points) – Users can view recent posts and edit their own profile description.
- Replies (extra credit) – Members can reply to individual posts, and replies appear underneath the original post.

## Install Dependencies

```bash
python -m pip install -r requirements.txt
```

## Initialize the Database

```bash
python db_create.py
```

## Run the Server

```bash
python -m uvicorn app:app --reload --port 8001
```

Open http://127.0.0.1:8001 in a browser.

## Run Tests

```bash
python -m pytest
```

Each test in test_app.py uses a separate temporary database.

## Recreating Demo Data

If Render resets, the database and sample posts are automatically recreated. Create a new account, log in, and use Create Message to add posts. Use My Profile to add a description.
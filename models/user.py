"""User classes: one base class and one subclass per role.

The API turns every database row into one of these objects. Permission checks
then ask the object ("can you do this?"), and each role answers in its own way.
That is polymorphism: the same method call, different behaviour per subclass.
"""

from werkzeug.security import check_password_hash


# Course topic: classes, constructors, access modifiers
class User:
    """Base class with everything all roles share."""

    # Actions this kind of user may perform. Each subclass replaces this set.
    # Course topic: sets (frozenset is a set that cannot be changed)
    ALLOWED_ACTIONS = frozenset()

    def __init__(self, user_id, username, full_name, email, role, password_hash=""):
        self.id = user_id                      # public: anyone may read it
        self.username = username               # used to log in
        self.full_name = full_name
        self.email = email
        self._role = role                      # protected (one underscore): for this class and subclasses
        self.__password_hash = password_hash   # private (two underscores): Python renames it to
                                               # _User__password_hash, so outside code cannot
                                               # accidentally read or print it

    @property
    def role(self):
        """Read-only view of the protected _role field."""
        return self._role

    def check_password(self, raw_password):
        """True if raw_password matches the stored hash. The hash itself never
        leaves this class; callers only get a yes or no."""
        if not self.__password_hash:
            return False
        return check_password_hash(self.__password_hash, raw_password)

    def to_dict(self):
        """Safe dictionary for JSON responses: the password hash is left out."""
        return {"id": self.id, "username": self.username, "full_name": self.full_name,
                "email": self.email, "role": self._role}

    def can(self, action):
        """Inherited by every subclass unchanged; the answer differs only
        because each subclass has its own ALLOWED_ACTIONS."""
        return action in self.ALLOWED_ACTIONS

    # The three methods below are OVERRIDDEN in each subclass (polymorphism).
    # The base versions deny everything, so a forgotten override is safe.
    def dashboard_name(self):
        return "Dashboard"

    def can_view_request(self, request_row):
        return False

    def can_view_session(self, session_row):
        return False

    @staticmethod
    def from_row(row):
        """Build the right subclass from a users-table row (a dict)."""
        # Course topic: dictionaries (role name -> class)
        classes = {"coordinator": Coordinator, "tutor": Tutor, "tutee": Tutee}
        user_class = classes.get(row["role"])
        if user_class is None:
            raise ValueError(f"Unknown role: {row['role']}")
        return user_class(row["id"], row["username"], row["full_name"], row["email"],
                          row.get("password_hash", ""))

    def __repr__(self):
        return f"<{type(self).__name__} {self.id} {self.username}>"


# Course topic: inheritance (each subclass inherits from User)
class Coordinator(User):
    ALLOWED_ACTIONS = frozenset({"manage_users", "view_reports", "view_pipeline"})

    def __init__(self, user_id, username, full_name, email, password_hash=""):
        super().__init__(user_id, username, full_name, email, "coordinator", password_hash)

    # Course topic: polymorphism (overridden methods)
    def dashboard_name(self):
        return "Coordinator Dashboard"

    def can_view_request(self, request_row):
        return True  # Coordinators can read every request.

    def can_view_session(self, session_row):
        return True  # ...and every session.


class Tutor(User):
    ALLOWED_ACTIONS = frozenset({"manage_availability", "manage_sessions"})

    def __init__(self, user_id, username, full_name, email, password_hash=""):
        super().__init__(user_id, username, full_name, email, "tutor", password_hash)

    def dashboard_name(self):
        return "Tutor Dashboard"

    def can_view_request(self, request_row):
        # Tutors see open (pending) requests so they can pick one to book.
        return request_row["status"] == "pending"

    def can_view_session(self, session_row):
        return session_row["tutor_id"] == self.id  # Only their own sessions.


class Tutee(User):
    ALLOWED_ACTIONS = frozenset({"manage_requests"})

    def __init__(self, user_id, username, full_name, email, password_hash=""):
        super().__init__(user_id, username, full_name, email, "tutee", password_hash)

    def dashboard_name(self):
        return "Tutee Dashboard"

    def can_view_request(self, request_row):
        return request_row["tutee_id"] == self.id  # Only their own requests.

    def can_view_session(self, session_row):
        return session_row["tutee_id"] == self.id  # Only their own sessions.

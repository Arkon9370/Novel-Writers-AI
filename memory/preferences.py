from config.preferences import Preferences
from memory.project_locks import mutation_lock
from memory.sql_models import WorkspacePreferences
from memory.sql_store import session_scope


def get_preferences(principal: str | None) -> Preferences:
    with session_scope() as session:
        row = session.get(WorkspacePreferences, principal or "local")
        return Preferences.model_validate(row.values) if row else Preferences()


def save_preferences(principal: str | None, preferences: Preferences) -> None:
    owner = principal or "local"
    with mutation_lock(f"preferences:{owner}"), session_scope() as session:
        values = preferences.model_dump(mode="json")
        row = session.get(WorkspacePreferences, owner)
        if row:
            row.values = values
        else:
            session.add(WorkspacePreferences(owner=owner, values=values))

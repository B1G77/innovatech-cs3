"""Who may do what (FR-14, Architecture Design §5.4). Pure functions, so tests can cover the
whole matrix without a database or Keycloak."""
HR_ADMIN = "hr-admin"
EMPLOYEE = "employee"
IT_ADMIN = "it-admin"
KNOWN_ROLES = frozenset({HR_ADMIN, EMPLOYEE, IT_ADMIN})


def can_list_employees(roles: frozenset) -> bool:
    return HR_ADMIN in roles or IT_ADMIN in roles


def can_change_employees(roles: frozenset) -> bool:
    """Onboard and offboard."""
    return HR_ADMIN in roles or IT_ADMIN in roles


def can_read_employee(roles: frozenset, own_id: int, target_id: int) -> bool:
    return can_list_employees(roles) or (EMPLOYEE in roles and own_id == target_id)


def can_read_audit(roles: frozenset) -> bool:
    return IT_ADMIN in roles

"""Project settings (Django style)."""

ROOT_URLCONF = "library.urls"
INSTALLED_APPS = ["catalog"]

LOAN_DAYS = 14  # a new loan is due this many days after it starts
RENEW_DAYS = 14  # a renewal moves the due date this many days
MAX_RENEWALS = 2  # renewals one loan may have
MAX_OPEN_LOANS = 3  # open loans one member may have

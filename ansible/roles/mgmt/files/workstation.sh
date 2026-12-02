#!/bin/sh
# Entry point for the onboarding workflow (Systems Manager Run Command on mgmt01):
#   workstation.sh create <employee_id> <role>    clone, set up and register ws-<id>
#   workstation.sh destroy <employee_id>          archive the work files on srv01, then snapshot,
#                                                 power off and archive ws-<id>
#   workstation.sh purge <days>                   delete archived workstations older than <days>
exec /opt/innovatech/venv/bin/python3 /opt/innovatech/workstation.py "$@"

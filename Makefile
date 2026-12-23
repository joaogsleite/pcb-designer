# KiCad shortcuts. Usage: make <target> PROJECT=projects/<name>
PROJECT ?=

.PHONY: help install verify new check export example

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-10s %s\n", $$1, $$2}'

install: ## Install Python 3 (if missing) + KiCad (macOS/Linux) and verify
	./scripts/install.sh

verify: ## Check the KiCad installation
	./scripts/verify-install.sh

new: ## Scaffold a project: make new PROJECT=my-board
	@test -n "$(PROJECT)" || { echo "usage: make new PROJECT=<name>"; exit 1; }
	./scripts/new-project.sh $(PROJECT)

check: ## Run ERC+DRC: make check PROJECT=<name> (or projects/<name>)
	@test -n "$(PROJECT)" || { echo "usage: make check PROJECT=<name>"; exit 1; }
	./scripts/check.sh $(PROJECT)

export: ## Export fab outputs: make export PROJECT=<name> (or projects/<name>)
	@test -n "$(PROJECT)" || { echo "usage: make export PROJECT=<name>"; exit 1; }
	./scripts/export.sh $(PROJECT)

example: ## Run ERC/DRC + exports on the first project (blink-led)
	./scripts/check.sh projects/blink-led
	./scripts/export.sh projects/blink-led

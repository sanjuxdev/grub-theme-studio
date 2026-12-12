THEME ?= Matrix-Morpheus-DualBoot

.PHONY: assets check install uninstall

assets:
	python3 tools/build_assets.py

check:
	bash tests/check-theme.sh

install:
	sudo ./install.sh --theme $(THEME)

uninstall:
	@echo "Pass --restore-backup PATH to uninstall.sh, e.g.:"
	@echo "  sudo ./uninstall.sh --theme $(THEME) --restore-backup /etc/default/grub.bak.matrix-morpheus-TIMESTAMP"

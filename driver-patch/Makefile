# CachyOS Clang/LLD (LLVM=1) uyumlu DKMS / out-of-tree Makefile şablonu

KVER ?= $(shell uname -r)
KDIR ?= /lib/modules/$(KVER)/build

# Çekirdek Clang ile derlendiyse (CachyOS varsayılanı) LLVM=1 kullan
LLVM ?= 1

obj-m += uniwill-laptop.o
uniwill-laptop-y := uniwill-acpi.o uniwill-wmi.o

all:
	$(MAKE) -C $(KDIR) M=$(CURDIR) LLVM=$(LLVM) modules

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) LLVM=$(LLVM) clean

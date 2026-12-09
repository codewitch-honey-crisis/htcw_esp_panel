#!/usr/bin/env python3
# panel_pins_gen.py

# Device configuration - specify which buses each device supports
device_config = {
    "LCD": {
        "buses": ["SPI", "I2C"]
    },
    "TOUCH": {
        "buses": ["SPI", "I2C"]
    },
    "POWER": {
        "buses": ["SPI", "I2C"]
    },
    "SD": {
        "buses": ["SPI"]  # SD only supports SPI
    },
    "EXPANDER": {
        "buses": {"SPI", "I2C"}
    }
}

# Devices that may be placed on a software (bit-banged) SPI bus (SW_SPI_x).
# The LCD needs a DC line and bulk color transfers, and SD needs a real
# sdspi host, so neither can use one.
sw_spi_capable = ["TOUCH", "POWER", "EXPANDER"]
sw_spi_hosts = 4
# A software SPI bus is 4-wire only: CLK, MOSI (D00) and MISO (D01)
sw_spi_pins = ["CLK", "D00", "D01"]

# Pin definitions for each bus type
bus_pins = {
    "SPI": ["CLK", "D00", "D01", "D02", "D03", "D04", "D05", "D06", "D07"],
    "I2C": ["SCL", "SDA"]
}

def get_devices_for_bus(bus_type):
    """Get list of devices that support a given bus type"""
    return [dev for dev, config in device_config.items() if bus_type in config["buses"]]

def generate_header_includes():
    """Generate conditional header includes based on what's being used"""
    output = []
    
    output.append("""
// ============================================================================
// CONDITIONAL HEADER INCLUDES
// ============================================================================
""")
    
    # Check if any device uses SPI
    spi_devices = get_devices_for_bus("SPI")
    spi_conditions = []
    for dev in spi_devices:
        spi_conditions.append(f"defined({dev}_SPI_HOST)")
    
    if spi_conditions:
        output.append(f"""
// Include SPI headers if any device uses SPI
#if {' || '.join(spi_conditions)}
    #include "driver/spi_master.h"
    #define PANEL_USE_SPI
#endif""")
    
    # Check if any device uses a software SPI bus
    sw_conditions = [f"(defined({dev}_SPI_HOST) && PANEL_IS_SW_SPI({dev}_SPI_HOST))" for dev in spi_devices]
    if sw_conditions:
        joiner = ' || \\\n    '
        output.append(f"""
// Include the software SPI panel IO if any device uses a SW_SPI_x host
#if {joiner.join(sw_conditions)}
    #include "esp_lcd_panel_io_swspi.h"
    #define PANEL_USE_SWSPI
#endif""")

    # Check if any device uses I2C
    i2c_devices = get_devices_for_bus("I2C")
    i2c_conditions = []
    for dev in i2c_devices:
        i2c_conditions.append(f"defined({dev}_I2C_HOST)")
    
    if i2c_conditions:
        output.append(f"""
// Include I2C headers if any device uses I2C
#if {' || '.join(i2c_conditions)}
    #ifdef LEGACY_I2C
        #include "driver/i2c.h"
    #else
        #include "driver/i2c_master.h"
    #endif
    #define PANEL_USE_I2C
#endif""")
    
    return "\n".join(output)

def generate_bus_checks(bus_type):
    output = []
    devices = get_devices_for_bus(bus_type)
    pins = bus_pins[bus_type]
    
    if len(devices) < 2:
        return ""  # No pairs to check
    
    for i, dev1 in enumerate(devices):
        for dev2 in devices[i+1:]:
            output.append(f"""
// {dev1}-{dev2} {bus_type} bus sharing
#if defined({dev1}_{bus_type}_HOST) && defined({dev2}_{bus_type}_HOST) && ({dev1}_{bus_type}_HOST == {dev2}_{bus_type}_HOST)""")
            
            for pin in pins:
                # Check conflicts
                output.append(f"""
    #if defined({dev1}_PIN_NUM_{pin}) && defined({dev2}_PIN_NUM_{pin}) && \\
        ({dev1}_PIN_NUM_{pin} != -1) && ({dev2}_PIN_NUM_{pin} != -1) && \\
        ({dev1}_PIN_NUM_{pin} != {dev2}_PIN_NUM_{pin})
        #error "{dev1}_PIN_NUM_{pin} and {dev2}_PIN_NUM_{pin} conflict on same {bus_type} bus"
    #endif""")
                
                # Share pins bidirectionally
                output.append(f"""
    #if !defined({dev1}_PIN_NUM_{pin}) || ({dev1}_PIN_NUM_{pin} == -1)
        #if defined({dev2}_PIN_NUM_{pin}) && ({dev2}_PIN_NUM_{pin} != -1)
            #undef {dev1}_PIN_NUM_{pin}
            #define {dev1}_PIN_NUM_{pin} {dev2}_PIN_NUM_{pin}
        #endif
    #endif
    #if !defined({dev2}_PIN_NUM_{pin}) || ({dev2}_PIN_NUM_{pin} == -1)
        #if defined({dev1}_PIN_NUM_{pin}) && ({dev1}_PIN_NUM_{pin} != -1)
            #undef {dev2}_PIN_NUM_{pin}
            #define {dev2}_PIN_NUM_{pin} {dev1}_PIN_NUM_{pin}
        #endif
    #endif""")
            
            output.append("#endif\n")
    
    return "\n".join(output)

def generate_cross_host_checks(bus_type):
    """Generate checks to ensure devices on different hosts don't use same pins"""
    output = []
    devices = get_devices_for_bus(bus_type)
    pins = bus_pins[bus_type]
    
    if len(devices) < 2:
        return ""
    
    for i, dev1 in enumerate(devices):
        for dev2 in devices[i+1:]:
            output.append(f"""
// {dev1}-{dev2} {bus_type} cross-host conflict check
#if defined({dev1}_{bus_type}_HOST) && defined({dev2}_{bus_type}_HOST) && ({dev1}_{bus_type}_HOST != {dev2}_{bus_type}_HOST)""")
            
            for pin in pins:
                # Only check for conflicts, no sharing when on different hosts
                output.append(f"""
    #if defined({dev1}_PIN_NUM_{pin}) && defined({dev2}_PIN_NUM_{pin}) && \\
        ({dev1}_PIN_NUM_{pin} != -1) && ({dev2}_PIN_NUM_{pin} != -1) && \\
        ({dev1}_PIN_NUM_{pin} == {dev2}_PIN_NUM_{pin})
        #error "{dev1}_PIN_NUM_{pin} and {dev2}_PIN_NUM_{pin} both use GPIO " ##{dev1}_PIN_NUM_{pin} " but are on different {bus_type} hosts"
    #endif""")
            
            output.append("#endif\n")
    
    return "\n".join(output)

def generate_cs_uniqueness_checks():
    """Generate checks to ensure CS pins are unique across all SPI devices"""
    output = []
    spi_devices = get_devices_for_bus("SPI")
    
    if len(spi_devices) < 2:
        return ""
    
    output.append("""
// ============================================================================
// SPI CS (CHIP SELECT) PIN UNIQUENESS CHECKS
// ============================================================================
// CS pins must be unique across ALL devices, even on the same bus
""")
    
    for i, dev1 in enumerate(spi_devices):
        for dev2 in spi_devices[i+1:]:
            output.append(f"""
// {dev1}-{dev2} CS pin uniqueness check
#if defined({dev1}_PIN_NUM_CS) && defined({dev2}_PIN_NUM_CS) && \\
    ({dev1}_PIN_NUM_CS != -1) && ({dev2}_PIN_NUM_CS != -1) && \\
    ({dev1}_PIN_NUM_CS == {dev2}_PIN_NUM_CS)
    #error "{dev1}_PIN_NUM_CS and {dev2}_PIN_NUM_CS both use GPIO " ##{dev1}_PIN_NUM_CS " - CS pins must be unique"
#endif""")
    
    return "\n".join(output)

def generate_sw_spi_checks():
    """Generate checks for devices placed on software SPI buses"""
    output = []
    output.append("""
// ============================================================================
// SOFTWARE SPI CHECKS
// ============================================================================
// Pin conflicts and bus sharing for SW_SPI_x hosts are handled by the same
// SPI checks above, since a SW_SPI_x host is just another host value.
""")
    for dev in get_devices_for_bus("SPI"):
        if dev not in sw_spi_capable:
            output.append(f"""
#if defined({dev}_SPI_HOST) && PANEL_IS_SW_SPI({dev}_SPI_HOST)
    #error "{dev} cannot be placed on a software SPI bus (SW_SPI_x). Use a hardware SPI host."
#endif""")
            continue
        quad = [p for p in bus_pins["SPI"] if p not in sw_spi_pins and p != "CLK"]
        conds = " || \\\n        ".join(
            f"(defined({dev}_PIN_NUM_{p}) && ({dev}_PIN_NUM_{p} != -1))" for p in quad)
        output.append(f"""
#if defined({dev}_SPI_HOST) && PANEL_IS_SW_SPI({dev}_SPI_HOST)
    #if !defined({dev}_PIN_NUM_CLK) || ({dev}_PIN_NUM_CLK == -1)
        #error "{dev} is on a software SPI bus but has no CLK pin"
    #endif
    #if {conds}
        #error "{dev} is on a software SPI bus, which only supports CLK, MOSI and MISO (no quad/octal data pins)"
    #endif
#endif""")
    return "\n".join(output)

def generate_sw_spi_consolidation():
    """Generate SW_SPI_x host-level pin definitions from device pins"""
    output = []
    output.append("""
#ifdef PANEL_USE_SWSPI""")
    for host_num in range(1, sw_spi_hosts + 1):
        host = f"SW_SPI_{host_num}"
        conditions = [f"(defined({dev}_SPI_HOST) && ({dev}_SPI_HOST == {host}))" for dev in sw_spi_capable]
        output.append(f"""
// ------------- {host} consolidation -------------
#if {' || '.join(conditions)}
    #define {host}_HOST_USED""")
        for pin in sw_spi_pins:
            output.append(f"""
    // Consolidate {pin} for {host}""")
            for dev in sw_spi_capable:
                output.append(f"""
    #if defined({dev}_SPI_HOST) && ({dev}_SPI_HOST == {host}) && defined({dev}_PIN_NUM_{pin}) && ({dev}_PIN_NUM_{pin} != -1)
        #ifndef {host}_PIN_NUM_{pin}
            #define {host}_PIN_NUM_{pin} {dev}_PIN_NUM_{pin}
        #endif
    #endif""")
            output.append(f"""
    #ifndef {host}_PIN_NUM_{pin}
        #define {host}_PIN_NUM_{pin} -1
    #endif""")
        output.append(f"""
#endif // {host}""")
    output.append("""
#endif // PANEL_USE_SWSPI
""")
    return "\n".join(output)

def generate_host_consolidation():
    """Generate host-level pin definitions from device pins"""
    output = []
    
    output.append("""
// ============================================================================
// HOST-LEVEL PIN CONSOLIDATION
// ============================================================================
// Create host-specific defines from device pins
// This runs AFTER headers are included so SPI_1, SPI_2 etc are defined
""")
    
    # Only generate for hosts that are actually used
    output.append("""
#ifdef PANEL_USE_SPI""")
    
    # For SPI, start at 1 not 0
    for host_num in range(1, 5):  # SPI_1, SPI_2, SPI_3, SPI_4
        output.append(f"""
// ------------- SPI_{host_num} consolidation -------------
#ifdef SPI_{host_num}""")
        
        spi_devices = get_devices_for_bus("SPI")
        
        # Build condition string
        conditions = []
        for dev in spi_devices:
            conditions.append(f"(defined({dev}_SPI_HOST) && ({dev}_SPI_HOST == SPI_{host_num}))")
        
        if conditions:
            condition_str = " || ".join(conditions)
            output.append(f"""
#if {condition_str}
    #define SPI_{host_num}_HOST_USED""")
            
            # Consolidate each pin
            for pin in bus_pins["SPI"]:
                output.append(f"""
    
    // Consolidate {pin} for SPI_{host_num}""")
                for dev in spi_devices:
                    output.append(f"""
    #if defined({dev}_SPI_HOST) && ({dev}_SPI_HOST == SPI_{host_num}) && defined({dev}_PIN_NUM_{pin}) && ({dev}_PIN_NUM_{pin} != -1)
        #ifndef SPI_{host_num}_PIN_NUM_{pin}
            #define SPI_{host_num}_PIN_NUM_{pin} {dev}_PIN_NUM_{pin}
        #endif
    #endif""")
                
                # Always define the pin, defaulting to -1 if not set
                output.append(f"""
    #ifndef SPI_{host_num}_PIN_NUM_{pin}
        #define SPI_{host_num}_PIN_NUM_{pin} -1
    #endif""")
            
            output.append("\n#endif")
        
        output.append("\n#endif // SPI_{}".format(host_num))
    
    output.append("\n#endif // PANEL_USE_SPI\n")
    
    # I2C consolidation - I2C_1 and I2C_2
    output.append("""
#ifdef PANEL_USE_I2C""")
    
    for host_num in range(1, 3):  # I2C_1 and I2C_2
        output.append(f"""
// ------------- I2C_{host_num} consolidation -------------
#ifdef I2C_{host_num}""")
        
        i2c_devices = get_devices_for_bus("I2C")
        
        # Build condition string
        conditions = []
        for dev in i2c_devices:
            conditions.append(f"(defined({dev}_I2C_HOST) && ({dev}_I2C_HOST == I2C_{host_num}))")
        
        if conditions:
            condition_str = " || ".join(conditions)
            output.append(f"""
#if {condition_str}
    #define I2C_{host_num}_HOST_USED""")
            
            # Consolidate each pin
            for pin in bus_pins["I2C"]:
                output.append(f"""
    
    // Consolidate {pin} for I2C_{host_num}""")
                for dev in i2c_devices:
                    output.append(f"""
    #if defined({dev}_I2C_HOST) && ({dev}_I2C_HOST == I2C_{host_num}) && defined({dev}_PIN_NUM_{pin}) && ({dev}_PIN_NUM_{pin} != -1)
        #ifndef I2C_{host_num}_PIN_NUM_{pin}
            #define I2C_{host_num}_PIN_NUM_{pin} {dev}_PIN_NUM_{pin}
        #endif
    #endif""")
                
                # Always define the pin, defaulting to -1
                output.append(f"""
    #ifndef I2C_{host_num}_PIN_NUM_{pin}
        #define I2C_{host_num}_PIN_NUM_{pin} -1
    #endif""")
            
            # Handle I2C pullup consolidation
            output.append(f"""
    
    // Consolidate I2C pullup settings for I2C_{host_num}""")
            
            # Check for pullup mismatches
            pullup_checks = []
            for i, dev1 in enumerate(i2c_devices):
                for dev2 in i2c_devices[i+1:]:
                    pullup_checks.append(f"""
    #if defined({dev1}_I2C_HOST) && ({dev1}_I2C_HOST == I2C_{host_num}) && \\
        defined({dev2}_I2C_HOST) && ({dev2}_I2C_HOST == I2C_{host_num}) && \\
        defined({dev1}_I2C_PULLUP) && defined({dev2}_I2C_PULLUP) && \\
        ({dev1}_I2C_PULLUP != {dev2}_I2C_PULLUP)
        #warning "{dev1}_I2C_PULLUP and {dev2}_I2C_PULLUP mismatch on I2C_{host_num}"
    #endif""")
            
            output.extend(pullup_checks)
            
            # Set pullup if any device requests it
            for dev in i2c_devices:
                output.append(f"""
    #if defined({dev}_I2C_HOST) && ({dev}_I2C_HOST == I2C_{host_num}) && defined({dev}_I2C_PULLUP) && ({dev}_I2C_PULLUP)
        #ifndef I2C_{host_num}_PULLUP
            #define I2C_{host_num}_PULLUP 1
        #endif
    #endif""")
            
            output.append("\n#endif")
        
        output.append("\n#endif // I2C_{}".format(host_num))
    
    output.append("\n#endif // PANEL_USE_I2C\n")
    
    return "\n".join(output)

# Generate the file
with open("panel_pins.h", "w") as f:
    f.write("""// AUTO-GENERATED FILE - DO NOT EDIT
// Generated by panel_pins_gen.py
// This file handles shared bus pin verification and consolidation

#ifndef PANEL_PINS_H
#define PANEL_PINS_H

#include "panel_defs.h"
#include "panel_pin_aliases.h"
""")
    
    # FIRST: Include necessary headers
    header_includes = generate_header_includes()
    if header_includes:
        f.write(header_includes)
    
    f.write("""
// ============================================================================
// SHARED BUS PIN VERIFICATION AND CONSOLIDATION
// ============================================================================
""")
    
    # Generate checks for each bus type
    for bus_type in bus_pins.keys():
        # Same host checks (share pins)
        checks = generate_bus_checks(bus_type)
        if checks:
            f.write(f"\n// ============================================================================")
            f.write(f"\n// {bus_type} BUS SHARING (SAME HOST)")
            f.write(f"\n// ============================================================================\n")
            f.write(checks)
        
        # Different host checks (conflict detection only)
        cross_checks = generate_cross_host_checks(bus_type)
        if cross_checks:
            f.write(f"\n// ============================================================================")
            f.write(f"\n// {bus_type} CROSS-HOST CONFLICT DETECTION")
            f.write(f"\n// ============================================================================\n")
            f.write(cross_checks)
    
    # CS uniqueness checks
    cs_checks = generate_cs_uniqueness_checks()
    if cs_checks:
        f.write(cs_checks)
    
    # Software SPI checks
    f.write(generate_sw_spi_checks())

    # Host consolidation (now happens AFTER headers are included)
    host_consolidation = generate_host_consolidation()
    if host_consolidation:
        f.write(host_consolidation)

    # Software SPI host consolidation
    f.write(generate_sw_spi_consolidation())
    
    f.write("\n#endif // PANEL_PINS_H\n")

print("Generated panel_pins.h")
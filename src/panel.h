#ifndef PANEL_H
#define PANEL_H
#include <driver/spi_master.h>
#ifdef LEGACY_I2C
    #include <driver/i2c.h>
#else
    #include <driver/i2c_master.h>
#endif
#include "panel_maxes.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef SD_BUS
#include <esp_vfs_fat.h>
#include <sdmmc_cmd.h>
#include <driver/sdmmc_host.h>
#endif

#ifdef __cplusplus
extern "C" {
#endif

#ifdef PANEL_USE_SWSPI
/// @brief Retrieves a software SPI bus, creating the panel's software buses if needed.
/// Use this to attach additional devices (via esp_lcd_new_panel_io_swspi()) to a SW_SPI_x bus.
/// @param host The host, SW_SPI_1 through SW_SPI_4
/// @return The bus handle, or NULL if that bus is not used by the panel
swspi_bus_handle_t panel_sw_spi_bus(int host);
#endif

/// @brief Initializes everything the panel has, in the order it needs: power, I/O expander, display, touch and buttons.
/// An SD card isn't included. Use panel_sd_init() for that.
/// @remarks Call it on the core that will do the drawing. An RGB display's interrupt runs on the core that initialized it.
void panel_init(void);

#ifdef LCD_BUS
/// @brief Initializes the display
void panel_lcd_init(void);
/// @brief Sends a bitmap to the display
/// @param x1 The x1 coord
/// @param y1 The y1 coord
/// @param x2 The x2 coord
/// @param y2 The y2 coord
/// @param bitmap The bitmap data
void panel_lcd_flush(uint16_t x1, uint16_t y1, uint16_t x2, uint16_t y2, void* bitmap);
/// @brief Retrieves a buffer to draw in, whichever kind of display it is: a transfer buffer, or a frame buffer if LCD_DIRECT is 1.
/// Each is LCD_DRAW_BUFFER_SIZE bytes. Show what's drawn with panel_lcd_present()
/// @param index The index of the buffer. Use them in this order, starting with 0: the last frame buffer is the one that's on the display to begin with
/// @return The buffer, or NULL if there isn't one at that index
void* panel_lcd_draw_buffer(size_t index);
/// @brief Shows what was drawn in one of panel_lcd_draw_buffer()'s buffers. panel_lcd_flush_complete() is called once there's a buffer free to draw in again
/// @param x1 The x1 coord of what was drawn
/// @param y1 The y1 coord of what was drawn
/// @param x2 The x2 coord of what was drawn
/// @param y2 The y2 coord of what was drawn
/// @param buffer The buffer, as returned by panel_lcd_draw_buffer()
/// @remarks If LCD_DIRECT is 0 this sends the buffer to those coordinates, the same as panel_lcd_flush().
/// If it's 1, buffer is an entire frame, and the display changes over to it at the start of its next frame. panel_lcd_flush_complete()
/// is called at that point, because that's when the display is done with the frame buffer it was showing. Don't present another until then.
void panel_lcd_present(uint16_t x1, uint16_t y1, uint16_t x2, uint16_t y2, void* buffer);
/// @brief Retrieves the I/O handle for the LCD
/// @return The I/O handle, or NULL if it doesn't have one
void* panel_lcd_io_handle(void);
/// @brief Retrieves the handle for the LCD
/// @return The handle
/// @remarks Don't register event callbacks with it. ESP-IDF only keeps one set, so that would remove this library's.
void* panel_lcd_handle(void);
#if LCD_TRANSFER_SIZE > 0
/// @brief Returns the transfer buffer 
/// @return A pointer to the transfer buffer, of size LCD_TRANSFER_SIZE
void* panel_lcd_transfer_buffer(void);
#if LCD_SYNC_TRANSFER == 0
/// @brief Returns the secondary transfer buffer 
/// @return A pointer to the secondary transfer buffer, of size LCD_TRANSFER_SIZE
void* panel_lcd_transfer_buffer2(void);
#endif
#endif
#ifdef LCD_BCKL
#ifdef LCD_BCKL_PWM
/// @brief Sets the backlight's brightness
/// @param level The level, from 0 for off to 255 for full
void panel_lcd_backlight(uint8_t level);
#else
/// @brief Turns the backlight on or off
/// @param on True for on, or false for off
void panel_lcd_backlight(bool on);
#endif
#endif
#if LCD_BUS == PANEL_BUS_RGB || LCD_BUS == PANEL_BUS_MIPI
/// @brief Retrieves one of the driver's frame buffers
/// @param index The index of the frame buffer. The display starts out showing 0
/// @return The frame buffer, or NULL if there isn't one at that index
void* panel_lcd_framebuffer(size_t index);
/// @brief Called from an interrupt at each vertical sync. Implementing it is optional.
/// @remarks An RGB display isn't necessarily done with a frame buffer at this point. Use panel_lcd_present() to find out when it is.
void panel_lcd_on_vsync(void);
#endif
#if LCD_SYNC_TRANSFER == 0
/// @brief Called when a transfer is complete, and the buffer can be drawn in again. After panel_lcd_present() with LCD_DIRECT, it's when the
/// display has changed frame buffers. To be implemented by the panel_lcd_init() caller. It's usually called from an interrupt, so mark it IRAM_ATTR
void panel_lcd_flush_complete(void);
#endif
/// @brief Indicates how many flushes have occurred since the vblanking period was active
/// @return The number of draws that have occurred, or 0 if not supported
size_t panel_lcd_vsync_flush_count(void);
/// @brief Retrieves the current width of the display, taking rotation into account
/// @return The width in pixels
uint16_t panel_lcd_width(void);
/// @brief Retrieves the current height of the display, taking rotation into account
/// @return The height in pixels
uint16_t panel_lcd_height(void);
#ifdef LCD_ROTATION
/// @brief Rotates the display, and the touch panel if present, in 90 degree clockwise steps from the default orientation
/// @param rotation 0 for the default orientation, 1 for 90 degrees, 2 for 180 degrees or 3 for 270 degrees
/// @return True if successful, false if the rotation is out of range, panel_lcd_init() hasn't been called, or the display rejected it
/// @remarks Content already on the display is not redrawn. LCD_WIDTH and LCD_HEIGHT always refer to rotation 0.
bool panel_lcd_rotation(uint8_t rotation);
/// @brief Retrieves the current rotation
/// @return The rotation, 0 through 3
uint8_t panel_lcd_get_rotation(void);
#endif
#endif
#ifdef TOUCH_BUS
/// @brief Initializes the touch panel
void panel_touch_init(void);
/// @brief Updated the touch panel data
void panel_touch_update(void);
/// @brief Reads the touch scaled to the LCD (if present, otherwise, same as touch_read_raw). Follows panel_lcd_rotation() when available.
/// Touches outside the display area (overhang) come back outside 0..width-1/0..height-1, and at some rotations they are negative (read the values as int16_t)
/// @param in_out_count The touch count
/// @param out_x The x array
/// @param out_y The y array
/// @param out_strength The strength array
void panel_touch_read(size_t* in_out_count,uint16_t* out_x,uint16_t* out_y, uint16_t* out_strength);
/// @brief Like panel_touch_read(), but also retrieves the track ids
/// @param in_out_count The touch count
/// @param out_x The x array
/// @param out_y The y array
/// @param out_strength The strength array, or NULL
/// @param out_ids The track id array, or NULL. An id stays with a finger for as long as it's down. They're all 0 if esp_lcd_touch (prior to 1.2.0) or the touch driver doesn't support them
void panel_touch_read_ex(size_t* in_out_count,uint16_t* out_x,uint16_t* out_y, uint16_t* out_strength, uint8_t* out_ids);
/// @brief Reads the touch unscaled and unrotated
/// @param in_out_count The touch count
/// @param out_x The x array
/// @param out_y The y array
/// @param out_strength The strength array
void panel_touch_read_raw(size_t* in_out_count,uint16_t* out_x,uint16_t* out_y, uint16_t* out_strength);
/// @brief Like panel_touch_read_raw(), but also retrieves the track ids
/// @param in_out_count The touch count
/// @param out_x The x array
/// @param out_y The y array
/// @param out_strength The strength array, or NULL
/// @param out_ids The track id array, or NULL. An id stays with a finger for as long as it's down. They're all 0 if esp_lcd_touch (prior to 1.2.0) or the touch driver doesn't support them
void panel_touch_read_raw_ex(size_t* in_out_count,uint16_t* out_x,uint16_t* out_y, uint16_t* out_strength, uint8_t* out_ids);
/// @brief Retrieves the I/O handle for the touch panel
/// @return The I/O handle
void* panel_touch_io_handle(void);
/// @brief Retrieves the handle for the touch panel
/// @return The handle
void* panel_touch_handle(void);

#endif
#ifdef BUTTON
/// @brief Initializes the buttons
void panel_button_init(void);
/// @brief Indicates which buttons are pressed
/// @param pin The pin to read
/// @return True if pressed, otherwise false
bool panel_button_read(uint8_t pin);
/// @brief Reads all the buttons and returns a mask
/// @return A mask indicating the pins of the pressed buttons
uint64_t panel_button_read_all(void);
#endif
#ifdef POWER
/// @brief Initializes the power subsystem
void panel_power_init(void);
/// @brief Indicates the battery level or zero if not supported
/// @return The battery level as a percentage between 0 and 100, inclusive
int panel_power_battery_level(void);
/// @brief Indicates whether external power is plugged in or false if not supported
/// @return A boolean indicating whether or not the power is external
bool panel_power_ac_in(void);
/// @brief Indicated whether the battery is charging or false if not supported
/// @return A boolean indicating whether the battery is charging
bool panel_power_charging(void);
/// @brief Turns the panel off if supported. If supported, this function does not return.
void panel_power_off(void);
#endif
#ifdef SD_BUS
/// @brief Returns the handle for the mounted SD card
/// @return The handle, or NULL of no SD is mounted
sdmmc_card_t* panel_sd_handle();
/// @brief Unmounts any mounted SD card
void panel_sd_end();
/// @brief Mounts the SD card
/// @param format_on_fail True to format if the mount fails, otherwise false
/// @param max_files The max number of open files, or 0 for the default
/// @param alloc_unit_size The allocation unit size, or 0 for the default
/// @return True if successfully mounted, otherwise false
bool panel_sd_init(bool format_on_fail, size_t max_files, size_t alloc_unit_size);
#endif
#ifdef EXPANDER
/// @brief Initializes the I/O expander
void panel_expander_init(void);
/// @brief Returns the handle for the I/O expander 
/// @return The I/O expander handle
void* panel_expander_handle(void);
#endif
#ifdef __cplusplus
}
#endif
#endif // PANEL_H
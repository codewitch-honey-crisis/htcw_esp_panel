if(EXISTS "${CMAKE_SOURCE_DIR}/main/custom_panel.h")
    set(MAIN_INCLUDE "${CMAKE_SOURCE_DIR}/main")
else()
    set(MAIN_INCLUDE "")
endif()

idf_component_register(
    SRCS "./src/source/panel.c"
    INCLUDE_DIRS "." "./src" ${MAIN_INCLUDE}
    REQUIRES driver freertos esp_driver_ledc fatfs esp_lcd esp_mm
)

# Hack: Add include directories from any LCD/touch driver components
foreach(comp IN LISTS BUILD_COMPONENTS)
    if(comp MATCHES "lcd" OR comp MATCHES "touch" OR comp MATCHES "power" OR comp MATCHES "expander")
        idf_component_get_property(comp_dir ${comp} COMPONENT_DIR)
        target_link_libraries(${COMPONENT_LIB} INTERFACE idf::${comp})
        target_include_directories(${COMPONENT_LIB} PRIVATE
            "${comp_dir}" "${comp_dir}/include" "${comp_dir}/src")
        # esp_lcd_touch 1.2.0 deprecated esp_lcd_touch_get_coordinates() in favor of
        # esp_lcd_touch_get_data(). Its header has no version macro, so read the manifest.
        if(comp MATCHES "(^|__)esp_lcd_touch$" AND EXISTS "${comp_dir}/idf_component.yml")
            file(STRINGS "${comp_dir}/idf_component.yml" touch_ver_line REGEX "^version:")
            if(touch_ver_line MATCHES "([0-9]+\\.[0-9]+\\.[0-9]+)")
                if(CMAKE_MATCH_1 VERSION_GREATER_EQUAL "1.2.0")
                    target_compile_definitions(${COMPONENT_LIB} PRIVATE PANEL_TOUCH_GET_DATA=1)
                endif()
            endif()
        endif()
    endif()
endforeach()
# source code
target_sources (Hyperion
	PRIVATE
		"ImGuiOverlay.cpp"
		"Window.cpp"
)

if (PLATFORM_WINDOWS)
target_sources (Hyperion
	PRIVATE
		"WindowsWindow.cpp"
)
elseif(PLATFORM_LINUX)
target_sources (Hyperion
	PRIVATE
)
elseif(PLATFORM_MACOS)
target_sources (Hyperion
	PRIVATE
)
endif()

target_sources (Hyperion
	PRIVATE
		FILE_SET engineScope
		TYPE HEADERS
		FILES
)

if (PLATFORM_WINDOWS)
target_sources (Hyperion
	PRIVATE
		FILE_SET engineScope
		TYPE HEADERS
		FILES
			"WindowsWindow.h"
)
elseif(PLATFORM_LINUX)
target_sources (Hyperion
	PRIVATE
		FILE_SET engineScope
		TYPE HEADERS
		FILES
)
elseif(PLATFORM_MACOS)
target_sources (Hyperion
	PRIVATE
		FILE_SET engineScope
		TYPE HEADERS
		FILES
)
endif()

add_subdirectory ("Adapters")

#include "Graphics/Gui/Window.h"

#ifdef PLATFORM_WINDOWS
#include "Graphics/Gui/WindowsWindow.h"
#endif

namespace Hyperion
{
	std::unique_ptr<Window> Window::create(const WindowProps& props)
	{
#ifdef PLATFORM_WINDOWS
		return std::make_unique<WindowsWindow>(props);
#elifdef PLATFORM_LINUX
		throw std::runtime_error("Linux window support has not yet been added");
		return nullptr;
#elifdef PLATFORM_MACOS
		throw std::runtime_error("MacOS window support has not yet been added");
		return nullptr;
#else
		throw std::runtime_error("Unknown Platform; can't create Window");
		return nullptr;
#endif
	}
	const char** Window::requiredInstanceExtensions(uint32_t& extensionCount)
	{
#ifdef PLATFORM_WINDOWS
		return WindowsWindow::requiredInstanceExtensions(extensionCount);
#elifdef PLATFORM_LINUX
		throw std::runtime_error("Linux window support has not yet been added");
		return nullptr;
#elifdef PLATFORM_MACOS
		throw std::runtime_error("MacOS window support has not yet been added");
		return nullptr;
#else
		throw std::runtime_error("Unknown Platform; can't get required instance extension");
		return nullptr;
#endif
	}
}
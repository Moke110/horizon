# Application menu and navigation

The official Windows desktop opened its isolated sample at 1200 × 900 in both builds. The original title bar had a navigation button. The updated button toggled the sidebar repeatedly, including after closing the detached developer tools.

| Navigation | Before | After |
| --- | --- | --- |
| Expanded | [Before](before-expanded.png) | [After](after-expanded.png) |
| Collapsed | [Before](before-collapsed.png) | [After](after-collapsed.png) |

Opening [the application menu](after-menu.png) displayed 关于Horizon followed by 开发者工具. The trigger and both items had zero-width borders. The [version dialog](after-version.png) displayed v1.0.0-beta.1. The detached [Chromium element inspector](after-devtools.png) reported the inspected target as horizon-app://desktop/index.html. Closing the inspector kept the desktop responsive.

The desktop build, type check and full Electron smoke passed. A separate panel-icons-only run failed its existing welcome-page check on both the baseline and updated builds.

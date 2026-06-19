import os

# DMG settings for dmgbuild
filename = 'mac_out/EDM.dmg'
volume_name = 'EDM Downloader'

# Layout
# You can define background image or color
background = 'builtin-arrow'

# Size and position of window
window_rect = ((100, 100), (600, 400))

# Icon sizes
icon_size = 128

# App position and Applications link position
app_name = 'EDM.app'
app_path = os.path.join('dist', app_name)

files = [app_path]

symlinks = {
    'Applications': '/Applications'
}

icon_locations = {
    app_name: (150, 200),
    'Applications': (450, 200)
}

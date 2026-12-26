#!/bin/bash
set -euo pipefail
npm install -g mise
uv venv --python 3.13 /opt/blender
uv pip install --python /opt/blender/bin/python 'bpy~=5.2.6' numpy
printf '#!/bin/sh\nexec /opt/blender/bin/python "$@"\n' > /usr/local/bin/blender-python
chmod +x /usr/local/bin/blender-python
blender-python -c 'import bpy; print("Blender", bpy.app.version_string)'

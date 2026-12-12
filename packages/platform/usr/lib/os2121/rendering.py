"""Identify the guest X11 renderer once, before the shell chooses its backend."""
import os
import subprocess


def renderer_report(text):
    values = {}
    for line in text.splitlines():
        key, _, value = line.strip().partition(':')
        if key in ('Accelerated', 'OpenGL renderer string', 'direct rendering'):
            values[key] = value.strip()
    renderer = values.get('OpenGL renderer string', '')
    acceleration = {'yes': 'hardware', 'no': 'software'}.get(values.get('Accelerated'), 'unknown')
    if any(name in renderer.lower() for name in ('llvmpipe', 'softpipe', 'swrast', 'software rasterizer', 'lavapipe', 'swiftshader')):
        acceleration = 'software'
    elif values.get('direct rendering','').lower() == 'no':
        acceleration = 'unknown'
    elif (acceleration == 'unknown' and values.get('direct rendering') == 'Yes'
          and renderer.upper().startswith('SVGA3D')):
        # Some X servers omit GLX_MESA_query_renderer but identify VMware's 3D driver.
        acceleration = 'hardware'
    return acceleration, renderer


def probe():
    try:
        result = subprocess.run(['/usr/bin/glxinfo', '-B'], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, errors='replace', timeout=4,
                                env={**os.environ, 'LC_ALL': 'C'})
        if result.returncode == 0:
            return renderer_report(result.stdout)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return 'unknown', ''


def shell_policy():
    # Only request persistent compositing after a positive GPU probe. A
    # second session attempt always takes precedence over the GLX report.
    if os.environ.get('OS2121_SHELL_RENDERER') == 'software':
        return 'software'
    if os.environ.get('OS2121_OPENGL','').partition(':')[0] == 'hardware':
        return 'accelerated'
    return 'automatic'


def graphics_details():
    kind, _, name = os.environ.get('OS2121_OPENGL', '').partition(':')
    return {
        'graphicsAcceleration': kind if kind in ('hardware', 'software') else 'unknown',
        'graphicsRenderer': name,
        'shellRendering': shell_policy(),
    }


if __name__ == '__main__':
    print(':'.join(probe()))

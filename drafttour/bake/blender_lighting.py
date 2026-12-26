"""The sun and the sky of a plan as numbers, and how Blender gets them. cycles_bake.py reads the numbers too."""


def daylight(plan):
    lighting = plan['lighting']
    warmth = lighting['warmth']
    x, up, depth = plan['sun']
    return dict(sun=13 * lighting['direct'], angle=.004 + .04 * lighting['softness'], sunlight=(1, 1 - .45 * warmth, 1 - .8 * warmth), toward=(x, -depth, up),
                sky=2.2 * lighting['sky'], blue=(.3, .48, 1) if lighting.get('night') else (.78, .88, 1))


def set_daylight(sun, background, plan, vector):
    """Apply the resolved plan settings to Blender's sun object and sky shader."""
    is_ = daylight(plan)
    sun.data.energy, sun.data.angle, sun.data.color = is_['sun'], is_['angle'], is_['sunlight']
    sun.rotation_euler = vector(is_['toward']).to_track_quat('Z', 'Y').to_euler()
    background.inputs[0].default_value = (*is_['blue'], 1)
    background.inputs[1].default_value = is_['sky']

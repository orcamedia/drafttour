"""Apply the resolved plan settings to Blender's sun object and sky shader."""


def set_daylight(sun, background, plan, vector):
    lighting = plan['lighting']
    sun.data.energy = 13 * lighting['direct']
    sun.data.angle = .004 + .04 * lighting['softness']
    warmth = lighting['warmth']
    sun.data.color = (1, 1 - .45 * warmth, 1 - .8 * warmth)
    x, up, depth = plan['sun']
    sun.rotation_euler = vector((x, -depth, up)).to_track_quat('Z', 'Y').to_euler()
    background.inputs[0].default_value = (.3, .48, 1, 1) if lighting.get('night') else (.78, .88, 1, 1)
    background.inputs[1].default_value = 2.2 * lighting['sky']

/* In the place of Blender's file with this name, which has another licence. DraftTour makes its own picture of the sky
 * (render/sky.py), so the sky that Cycles would work out itself stays black. */
#pragma once

inline float SKY_earth_intersection_angle(float) { return 0; }

inline void SKY_none(float *a, float *b)
{
  for (int i = 0; i < 3; i++) a[i] = b[i] = 0;
}

inline void SKY_single_scattering_precompute_sun(float, float, float, float, float, float *a, float *b) { SKY_none(a, b); }
inline void SKY_multiple_scattering_precompute_sun(float, float, float, float, float, float, float *a, float *b) { SKY_none(a, b); }

inline void SKY_single_scattering_precompute_texture(float *to, int stride, int w, int h, float, float, float, float, float)
{
  for (long i = 0; i < long(stride) * w * h; i++) to[i] = 0;
}
inline void SKY_multiple_scattering_precompute_texture(float *to, int stride, int w, int h, float, float, float, float, float)
{
  for (long i = 0; i < long(stride) * w * h; i++) to[i] = 0;
}

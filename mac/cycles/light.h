/* DraftTour: the light that falls on surfaces, instead of a picture. `cycles --light jobs.txt scene.xml` does it.
 *
 * A line of jobs.txt is: the name of a mesh, width, height, rays for each point, the file that says where the points are, the file for the light,
 * and the file with a direction for each point, or - to leave the grain in the light. The files hold plain floats, from the bottom row up.
 * A point has seven: how near it is to the first and to the second corner of its triangle (0 to 1), which triangle (a whole number, -1 for
 * none), and what the first two gain from one point to the next, to the right and then up: first, first, second, second.
 * The light has three: red, green and blue, as if the surface were white. */

#pragma once

#include <OpenImageDenoise/oidn.h>

#include "scene/background.h"
#include "scene/bake.h"
#include "scene/integrator.h"
#include "scene/object.h"
#include "scene/pass.h"
#include "session/output_driver.h"

CCL_NAMESPACE_BEGIN

struct LightJob {
  string mesh, points, light, directions;
  int width, height, samples;
};

static bool light_read(const string &path, vector<float> &to)
{
  FILE *file = path_fopen(path, "rb");
  const bool whole = file && fread(to.data(), sizeof(float), to.size(), file) == to.size() && fgetc(file) == EOF;
  if (file) {
    fclose(file);
  }
  return whole;
}

class LightDriver : public OutputDriver {
 public:
  LightDriver(const vector<float> &points, vector<float> &light) : points_(points), light_(light) {}

  bool read_render_tile(const Tile &tile) override
  {
    const size_t count = size_t(tile.size.x) * tile.size.y;
    vector<float> where(count * 3), step(count * 4);
    for (int y = 0; y < tile.size.y; y++) {
      const float *from = &points_[((size_t(tile.offset.y) + y) * tile.full_size.x + tile.offset.x) * 7];
      for (int x = 0; x < tile.size.x; x++, from += 7) {
        const size_t i = size_t(y) * tile.size.x + x;
        memcpy(&where[i * 3], from, 3 * sizeof(float));
        memcpy(&step[i * 4], from + 3, 4 * sizeof(float));
      }
    }
    return tile.set_pass_pixels("BakePrimitive", 3, where.data()) &&
           tile.set_pass_pixels("BakeDifferential", 4, step.data());
  }

  void write_render_tile(const Tile &tile) override
  {
    vector<float> part(size_t(tile.size.x) * tile.size.y * 3);
    done = tile.get_pass_pixels("light", 3, part.data());
    for (int y = 0; y < tile.size.y; y++) {
      memcpy(&light_[((size_t(tile.offset.y) + y) * tile.full_size.x + tile.offset.x) * 3],
             &part[size_t(y) * tile.size.x * 3],
             tile.size.x * 3 * sizeof(float));
    }
  }

  bool done = false;

 private:
  const vector<float> &points_;
  vector<float> &light_;
};

/* Take the grain out. The directions keep surfaces apart that only lie side by side in the picture. */
static bool light_clean(const LightJob &job, vector<float> &light)
{
  vector<float> directions(light.size()), white(light.size(), 1.0f);
  if (!light_read(job.directions, directions)) {
    fprintf(stderr, "Cannot read %s\n", job.directions.c_str());
    return false;
  }
  OIDNDevice device = oidnNewDevice(OIDN_DEVICE_TYPE_DEFAULT);
  oidnCommitDevice(device);
  const size_t bytes = light.size() * sizeof(float);
  OIDNBuffer color = oidnNewBuffer(device, bytes), albedo = oidnNewBuffer(device, bytes),
             normal = oidnNewBuffer(device, bytes);
  bool good = color && albedo && normal;
  if (good) {
    oidnWriteBuffer(color, 0, bytes, light.data());
    oidnWriteBuffer(albedo, 0, bytes, white.data());
    oidnWriteBuffer(normal, 0, bytes, directions.data());
    OIDNFilter filter = oidnNewFilter(device, "RT");
    oidnSetFilterImage(filter, "color", color, OIDN_FORMAT_FLOAT3, job.width, job.height, 0, 0, 0);
    oidnSetFilterImage(filter, "albedo", albedo, OIDN_FORMAT_FLOAT3, job.width, job.height, 0, 0, 0);
    oidnSetFilterImage(filter, "normal", normal, OIDN_FORMAT_FLOAT3, job.width, job.height, 0, 0, 0);
    oidnSetFilterImage(filter, "output", color, OIDN_FORMAT_FLOAT3, job.width, job.height, 0, 0, 0);
    oidnSetFilterBool(filter, "hdr", true);
    oidnSetFilterBool(filter, "cleanAux", true);
    oidnCommitFilter(filter);
    oidnExecuteFilter(filter);
    oidnReleaseFilter(filter);
    oidnReadBuffer(color, 0, bytes, light.data());
  }
  const char *message = "no memory";
  if (oidnGetDeviceError(device, &message) != OIDN_ERROR_NONE || !good) {
    fprintf(stderr, "The grain could not be taken out: %s\n", message);
    good = false;
  }
  for (OIDNBuffer buffer : {color, albedo, normal}) {
    if (buffer) {
      oidnReleaseBuffer(buffer);
    }
  }
  oidnReleaseDevice(device);
  return good;
}

/* Before the scene is loaded, so that the right kernels are. */
static void light_prepare(Scene *scene)
{
  scene->bake_manager->set_baking(scene, true);
  Pass *pass = scene->create_node<Pass>();
  pass->set_name(ustring("light"));
  pass->set_type(PASS_DIFFUSE);
  pass->set_include_albedo(false);
  scene->integrator->set_use_direct_light(true);
  scene->integrator->set_use_indirect_light(true);
  scene->integrator->set_use_diffuse(true);
  scene->integrator->set_use_glossy(false);
  scene->integrator->set_use_transmission(false);
  scene->background->set_transparent(true);
}

static bool light_run(Session *session, SessionParams params, const string &path)
{
  FILE *list = path_fopen(path, "r");
  if (!list) {
    fprintf(stderr, "Cannot read %s\n", path.c_str());
    return false;
  }
  vector<LightJob> jobs;
  char mesh[64], points[256], light[256], directions[256];
  LightJob job;
  while (fscanf(list, "%63s %d %d %d %255s %255s %255s", mesh, &job.width, &job.height, &job.samples, points, light, directions) == 7) {
    const string base = path_dirname(path);
    job.mesh = mesh;
    job.points = path_join(base, points);
    job.light = path_join(base, light);
    job.directions = string(directions) == "-" ? "" : path_join(base, directions);
    jobs.push_back(job);
  }
  fclose(list);

  Scene *scene = session->scene.get();
  for (const LightJob &job : jobs) {
    if (job.width < 1 || job.height < 1 || job.width > 16384 || job.height > 16384 || job.samples < 1) {
      fprintf(stderr, "%s: a wrong size or number of rays\n", job.mesh.c_str());
      return false;
    }
    const size_t count = size_t(job.width) * job.height;
    vector<float> where(count * 7), found(count * 3);
    if (!light_read(job.points, where)) {
      fprintf(stderr, "Cannot read %s\n", job.points.c_str());
      return false;
    }
    bool there = false;
    {
      const thread_scoped_lock lock(scene->mutex);
      for (Object *object : scene->objects) {
        const bool mine = object->name == job.mesh;
        there |= mine;
        object->set_is_bake_target(mine);
        if (object->is_modified()) {
          object->tag_update(scene);
        }
      }
      scene->bake_manager->tag_update();
    }
    if (!there) {
      fprintf(stderr, "There is no mesh %s\n", job.mesh.c_str());
      return false;
    }
    auto driver = make_unique<LightDriver>(where, found);
    const LightDriver *told = driver.get();
    session->set_output_driver(std::move(driver));
    params.samples = job.samples;
    BufferParams size;
    size.width = size.full_width = size.window_width = job.width;
    size.height = size.full_height = size.window_height = job.height;
    size.layer = job.mesh;
    session->reset(params, size);
    session->start();
    session->wait();
    if (session->progress.get_error() || session->progress.get_cancel() || !told->done) {
      fprintf(stderr, "%s\n", session->progress.get_error() ? session->progress.get_error_message().c_str() : "No light was found");
      return false;
    }
    if (!job.directions.empty() && !light_clean(job, found)) {
      return false;
    }
    FILE *file = path_fopen(job.light, "wb");
    const bool whole = file && fwrite(found.data(), sizeof(float), found.size(), file) == found.size();
    if (!file || fclose(file) != 0 || !whole) {
      fprintf(stderr, "Cannot write %s\n", job.light.c_str());
      return false;
    }
    printf("\nLIGHT %s\n", path_filename(job.light).c_str());
    fflush(stdout);
  }
  return true;
}

CCL_NAMESPACE_END

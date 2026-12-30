// Headless CPU path tracer. Coordinates are the viewer's metres, Y up.
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <memory>
#include <thread>
#include <vector>
using namespace std;

constexpr float pi = 3.14159265f, eps = .00015f;
struct V {
    float x=0,y=0,z=0;
    float operator[](int i) const { return i==0?x:i==1?y:z; }
    V operator+(V b) const { return {x+b.x,y+b.y,z+b.z}; }
    V operator-(V b) const { return {x-b.x,y-b.y,z-b.z}; }
    V operator*(V b) const { return {x*b.x,y*b.y,z*b.z}; }
    V operator*(float s) const { return {x*s,y*s,z*s}; }
};
float dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
V unit(V a){return a*(1/sqrtf(max(dot(a,a),1e-20f)));}
V low(V a,V b){return {min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)};}
V high(V a,V b){return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};}
const V white{1,1,1};
thread_local uint32_t seed;
float rnd(){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return (seed>>8)*(1.f/16777216);}
V hemisphere(V n){
    V a=unit(cross(n,abs(n.x)<.8f?V{1,0,0}:V{0,1,0}));
    float u=rnd(),t=2*pi*rnd();
    return n*sqrtf(1-u)+(a*cosf(t)+cross(n,a)*sinf(t))*sqrtf(u);
}
struct Vertex { V p,n; float u,v,id; };
struct Triangle {
    Vertex a,b,c;
    V centre() const {return (a.p+b.p+c.p)*(1.f/3);}
};
struct Surface {
    V color;
    float rough,metal,alpha,scale,co,si;
    int kind,w,h,from;                                      // from: the material whose file has the picture
    shared_ptr<vector<unsigned char>> pixels;
    V sample(float u,float v,float& opacity) const {
        opacity=1;
        if(!w) return color;
        float x=(u*co-v*si)/scale, y=(v*co+u*si)/scale;
        int i=min(w-1,int((x-floorf(x))*w)),j=min(h-1,int((y-floorf(y))*h));
        auto p=&(*pixels)[(j*w+i)*4];
        opacity=p[3]/255.f;
        V s={p[0]/255.f,p[1]/255.f,p[2]/255.f};
        return s*s*color;
    }
};
struct Lamp {V p,u,v,dir,power;float edge=0,gain=0;int table=-1;V start;};       // edge: the tangent of the angle at which a cone ends, or 0
vector<Lamp> lamps;
// A lamp with a light file, as gain() in lightfiles.py measures it: rows for the directions around it, against the clock from above, and in a row a number for every degree away from its axis.
struct Table {int around=1,away=91;vector<float> gain;};
vector<Table> tables;
float measured(const Lamp& lamp,V l){                      // l: from the surface to the lamp
    const auto& q=tables[lamp.table];
    V side{lamp.start.z,0,-lamp.start.x};
    float a=acosf(clamp(-dot(lamp.dir,l),-1.f,1.f))*57.29578f,b=atan2f(-dot(side,l),-dot(lamp.start,l))/6.2831853f;
    if(a>=q.away-1)return 0;
    b=(b-floorf(b))*q.around;
    int i=int(a),j=int(b)%q.around,k=(j+1)%q.around;
    float s=a-i,t=b-floorf(b);
    auto at=[&](int row){return q.gain[row*q.away+i]*(1-s)+q.gain[row*q.away+i+1]*s;};
    return at(j)*(1-t)+at(k)*t;
}
vector<Surface> materials;
vector<Triangle> tris;
struct Node {
    V lo=white*1e9f,hi=white*(-1e9f);
    int left=0,right=0,start=0,count=0,axis=0;
};
vector<Node> nodes;
// Median split along the longest centroid axis. Nodes use indices so growth
// during construction never invalidates a child reference.
int build(int start,int end){
    Node n;
    V a=n.lo,b=n.hi;
    for(int i=start;i<end;i++){
        const auto& t=tris[i];
        n.lo=low(n.lo,low(t.a.p,low(t.b.p,t.c.p)));
        n.hi=high(n.hi,high(t.a.p,high(t.b.p,t.c.p)));
        a=low(a,t.centre());b=high(b,t.centre());
    }
    int index=nodes.size();
    nodes.emplace_back();
    if(end-start<=5){n.start=start;n.count=end-start;}
    else {
        V d=b-a;
        int k=d.x>d.y?0:1;
        if(d.z>d[k]) k=2;
        n.axis=k;
        int mid=(start+end)/2;
        nth_element(tris.begin()+start,tris.begin()+mid,tris.begin()+end,
            [k](const Triangle& a,const Triangle& b){return a.centre()[k]<b.centre()[k];});
        n.left=build(start,mid);n.right=build(mid,end);
    }
    nodes[index]=n;
    return index;
}
struct Hit {float t=1e6f; V normal,color; const Surface* mat=nullptr;};
bool intersect(V p,V d,Hit& hit,bool shadow=false){
    auto inv=[](float v){return abs(v)>1e-10f?1/v:1e10f;};
    V r={inv(d.x),inv(d.y),inv(d.z)};
    int stack[64]={0},top=1;
    while(top){
        const Node& n=nodes[stack[--top]];
        V a=(n.lo-p)*r,b=(n.hi-p)*r,l=low(a,b),h=high(a,b);
        if(max(max(l.x,l.y),max(l.z,eps))>min(min(h.x,h.y),min(h.z,hit.t))) continue;
        if(!n.count){
            bool forward=d[n.axis]>=0;
            stack[top++]=forward?n.right:n.left;
            stack[top++]=forward?n.left:n.right;
            continue;
        }
        for(int i=n.start;i<n.start+n.count;i++){
            const auto& t=tris[i];
            V e=t.b.p-t.a.p,f=t.c.p-t.a.p,q=cross(d,f),s=p-t.a.p;
            float det=dot(e,q);
            if(abs(det)<1e-11f)continue;
            float u=dot(s,q)/det;
            if(u<0||u>1)continue;
            V m=cross(s,e);
            float v=dot(d,m)/det;
            if(v<0||u+v>1)continue;
            float dist=dot(f,m)/det;
            if(dist<eps||dist>=hit.t)continue;
            const Surface& mat=materials[int(t.a.id)];
            if(shadow && (mat.kind==1 || mat.kind==4 || mat.kind==3 && rnd()<.6f))continue;
            if(shadow && mat.alpha<=0)return true;
            float w=1-u-v,alpha;
            V color=mat.sample(w*t.a.u+u*t.b.u+v*t.c.u,w*t.a.v+u*t.b.v+v*t.c.v,alpha);
            if(alpha<mat.alpha)continue;
            if(shadow)return true;
            V norm=unit(t.a.n*w+t.b.n*u+t.c.n*v);
            if(dot(norm,norm)<.5f)norm=unit(cross(e,f));
            hit={dist,dot(norm,d)>0?norm*(-1):norm,color,&mat};
        }
    }
    return hit.mat!=nullptr;
}
V sun,solar,sky;
float softness,glow;
V direct(V p,V n){
    V l=unit(sun+hemisphere(sun)*softness);
    V light{};
    Hit block;
    float cosine=dot(n,l);
    if(cosine>0 && !intersect(p,l,block,true))light=solar*cosine;
    if(lamps.empty())return light;
    const auto& lamp=lamps[int(rnd()*lamps.size())];
    V to=lamp.p+lamp.u*(rnd()-.5f)+lamp.v*(rnd()-.5f)-p;
    float d2=dot(to,to);
    l=unit(to);
    float weight=max(0.f,dot(n,l))*max(0.f,-dot(lamp.dir,l));
    if(lamp.edge>0 && weight>0){
        float c=min(1.f,-dot(lamp.dir,l));
        weight*=max(0.f,lamp.edge-sqrtf(1-c*c)/c)*lamp.gain;
    }
    if(lamp.table>=0 && weight>0)weight*=measured(lamp,l);
    block.t=sqrtf(d2)-eps;
    if(weight>0 && !intersect(p,l,block,true))
        light=light+lamp.power*(weight*lamps.size()/max(.03f,d2));
    return light;
}
struct Pixel { V light,albedo,normal; float depth=0; };
V trace(V p,V d,Pixel& guide){
    V result{},weight=white;
    int glass=0;
    float distance=0;
    for(int bounce=0;bounce<5;bounce++){
        Hit h;
        if(!intersect(p,d,h)){
            V environment=sky*(.85f+.35f*d.y);
            if(!bounce){
                // The horizon fades to a neutral ground below the windows.
                float t=clamp(d.y*3.f,-1.f,1.f);
                environment=environment*(t>0?V{1-.64f*t,1-.36f*t,1}:V{1+.58f*t,1+.63f*t,1+.71f*t});
            }
            result=result+weight*environment;
            break;
        }
        V n=h.normal;
        p=p+d*h.t;
        distance+=h.t;
        const auto& m=*h.mat;
        if((m.kind==1 || m.kind==4 || m.kind==6) && glass++<12){
            if(m.kind==6 && !guide.depth){guide.normal=n;guide.depth=distance;guide.albedo=h.color*.5f+white*.5f;}      // coloured glass keeps its own edges
            // Thin window panes transmit daylight. Fresnel reflections grow at grazing angles.
            if(rnd()<.035f+.965f*powf(1+dot(d,n),5))d=d-n*(2*dot(d,n));
            else weight=weight*(m.kind==4?h.color*.6f+white*.4f:m.kind==6?h.color*.42f+white*.58f:V{.982f,.991f,.997f});
            p=p+d*eps;
            --bounce;continue;
        }
        // Thin curtains: some of the light goes straight through, the rest is spread to both sides.
        if(m.kind==3){
            if(glass<12 && rnd()<.45f){++glass;p=p+d*eps;--bounce;continue;}
            if(rnd()<.5f)n=n*(-1);
        }
        bool through=m.kind==5 && rnd()<.4f;                 // a leaf lets light through to its other side
        if(through)n=n*(-1);
        if(!bounce && !guide.depth){guide.normal=n;guide.depth=distance;guide.albedo=h.color;}
        if(m.kind==2){result=result+weight*h.color*glow;break;}
        p=p+n*eps;
        float reflect=m.metal+(1-m.metal)*(.035f+.5f*powf(1+dot(d,n),5))*(1-m.rough);
        if(!through && rnd()<reflect){
            V mirror=d-n*(2*dot(n,d));
            d=unit(mirror+hemisphere(mirror)*(m.rough*m.rough));
            if(dot(d,n)<0)d=mirror;
            weight=weight*(white*(1-m.metal)+h.color*m.metal);
        }else{
            weight=weight*h.color;
            result=result+weight*direct(p,n);
            d=hemisphere(n);
        }
        if(bounce>=2){
            if(rnd()>.75f)break;
            weight=weight*(1/.75f);
        }
    }
    return low(result,white*16);
}
istream& operator>>(istream& in,V& v){return in>>v.x>>v.y>>v.z;}
int main(){
    ifstream file("vertices.bin",ios::binary|ios::ate);
    if(!file||file.tellg()<=0||file.tellg()%sizeof(Triangle))return 1;
    tris.resize(file.tellg()/sizeof(Triangle));
    file.seekg(0);file.read(reinterpret_cast<char*>(tris.data()),tris.size()*sizeof(Triangle));
    ifstream in("job.txt");
    int count;
    if(!(in>>sun>>solar>>sky>>softness>>glow>>count))return 2;
    sun=unit(sun);
    materials.resize(count);
    for(int i=0;i<count;i++){
        auto& m=materials[i];
        if(!(in>>m.color>>m.rough>>m.metal>>m.alpha>>m.scale>>m.co>>m.si>>m.kind>>m.w>>m.h>>m.from))return 3;
        if(m.w && m.from<i)m.pixels=materials[m.from].pixels;
        else if(m.w){
            m.pixels=make_shared<vector<unsigned char>>(m.w*m.h*4);
            ifstream texture(to_string(i)+".rgba",ios::binary);
            if(!texture.read(reinterpret_cast<char*>(m.pixels->data()),m.pixels->size()))return 4;
        }
    }
    in>>count;
    lamps.resize(count);
    for(auto& l:lamps)if(!(in>>l.p>>l.u>>l.v>>l.dir>>l.power>>l.edge>>l.gain>>l.table>>l.start))return 5;
    in>>count;
    tables.resize(count);
    for(auto& q:tables){
        if(!(in>>q.around>>q.away)||q.around<1||q.around>360||q.away<2||q.away>181)return 5;
        q.gain.resize(q.around*q.away);
        for(auto& x:q.gain)if(!(in>>x))return 5;
    }
    for(auto& l:lamps)if(l.table>=count)return 5;
    for(auto& t:tris)if(!(t.a.id>=0&&t.a.id<materials.size()))return 6;
    build(0,int(tris.size()));
    int w,h,samples,pano;
    V origin,forward;
    float wide,shift;                                  // the picture's width at a distance of 1, and how far the lens is moved up, in widths
    ifstream camera("camera.txt");
    if(!(camera>>w>>h>>samples>>pano>>origin>>forward>>wide>>shift))return 8;
    V right=unit(cross(forward,{0,1,0})),up=cross(right,forward);
    vector<Pixel> pixels(w*h);
    atomic<int> row{0};
    auto render=[&](){
        for(int y;(y=row.fetch_add(1))<h;){
            if(y%8==0){printf("ROW %d\n",y);fflush(stdout);}
            for(int x=0;x<w;x++){
                seed=(y*w+x+1)*2654435761u;
                auto& pixel=pixels[y*w+x];
                for(int i=0;i<samples;i++){
                    float u=(x+rnd())/w-.5f,v=.5f-(y+rnd())/h;
                    V d=pano?(forward*cosf(2*pi*u)+right*sinf(2*pi*u))*cosf(pi*v)+up*sinf(pi*v)
                            :unit(forward+right*(wide*u)+up*(wide*(v*h/w+shift)));
                    Pixel g;
                    pixel.light=pixel.light+trace(origin,d,g)*(1.f/samples);
                    pixel.albedo=pixel.albedo+g.albedo*(1.f/samples);
                    if(!i){pixel.normal=g.normal;pixel.depth=g.depth;}
                }
            }
        }
    };
    vector<thread> pool;
    for(unsigned i=0;i<max(1u,min(32u,thread::hardware_concurrency()));i++)pool.emplace_back(render);
    for(auto& worker:pool)worker.join();
    ofstream out("frame.raw",ios::binary);
    if(!out.write(reinterpret_cast<char*>(pixels.data()),pixels.size()*sizeof(Pixel)))return 7;
    return 0;
}

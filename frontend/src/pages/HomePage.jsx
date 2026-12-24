import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Check,
  Compass,
  Layers,
  Palette,
  SlidersHorizontal,
  Sparkles,
  UploadCloud,
  Wand2,
} from 'lucide-react';
import OptionSelector from '../components/OptionSelector';
import { useAuth } from '../context/AuthContext';

const ROOM_OPTIONS = [
  { value: 'living room', label: 'Living Room' },
  { value: 'bedroom', label: 'Bedroom' },
  { value: 'kitchen', label: 'Kitchen' },
  { value: 'study room', label: 'Study' },
];

const STYLE_OPTIONS = [
  { value: 'Scandinavian', label: 'Scandinavian' },
  { value: 'Minimalist', label: 'Minimalist' },
  { value: 'Modern Indian', label: 'Modern Indian' },
  { value: 'Japandi', label: 'Japandi' },
];

const CURATED_PRESETS = [
  {
    code: '01',
    room: 'living room',
    style: 'Scandinavian',
    title: 'Warm Nordic Lounge',
    palette: ['#E9E6DF', '#C9A97E', '#3E3D3A', '#7A8B7B'],
    summary: 'Airy linen seating, pale oak finishes, layered daylight, and tactile acoustic rugs.',
  },
  {
    code: '02',
    room: 'bedroom',
    style: 'Japandi',
    title: 'Quiet Sanctuary Suite',
    palette: ['#DFDCD5', '#8C7A6B', '#2F2F2E', '#B7B2A9'],
    summary: 'Low-profile timber framing, diffused paper lanterns, and clutter-free serene symmetry.',
  },
  {
    code: '03',
    room: 'kitchen',
    style: 'Minimalist',
    title: 'Monolithic Culinary Space',
    palette: ['#F2F0EB', '#D5D2CA', '#464543', '#A68E74'],
    summary: 'Matte stone counters, concealed hardware, warm under-cabinet illumination, and clean sightlines.',
  },
  {
    code: '04',
    room: 'study room',
    style: 'Modern Indian',
    title: 'Crafted Atelier Study',
    palette: ['#EAE5DC', '#9D5C43', '#343434', '#C4A77D'],
    summary: 'Solid teak accents, woven cane textures, terracotta warmth, and ergonomic task lighting.',
  },
];

const PIPELINE_STEPS = [
  {
    step: '01',
    title: 'room capture',
    desc: 'Drag and drop any JPG, PNG, or WEBP room photograph. Files are validated and stored to your private workspace.',
    Icon: UploadCloud,
  },
  {
    step: '02',
    title: 'groq vision audit',
    desc: 'Identifies existing furniture, flooring, walls, windows, lighting fixtures, observed colors, and spatial constraints.',
    Icon: Sparkles,
  },
  {
    step: '03',
    title: 'ai plan & similarity',
    desc: 'Generates paint hex swatches, furniture, curtains, and budget guidance alongside CLIP + FAISS reference matches.',
    Icon: Layers,
  },
  {
    step: '04',
    title: 'flux.2 img2img render',
    desc: 'Transforms your room photo at adjustable strength with an interactive before/after comparison slider.',
    Icon: Wand2,
  },
];

export default function HomePage() {
  const navigate = useNavigate();
  const { isAuthenticated, health } = useAuth();
  const [selectedRoom, setSelectedRoom] = useState('living room');
  const [selectedStyle, setSelectedStyle] = useState('Scandinavian');

  const launchStudio = (room = selectedRoom, style = selectedStyle) => {
    navigate(`/studio?roomType=${encodeURIComponent(room)}&style=${encodeURIComponent(style)}`);
  };

  return (
    <div className="flex-1 flex flex-col">
      {/* 1. Editorial Hero Canvas (Roomie Template Composition) */}
      <section className="relative grid grid-cols-1 lg:grid-cols-12 items-center px-6 md:px-12 lg:px-16 pt-4 pb-14 lg:pb-10 min-h-[calc(100vh-88px)]">
        {/* Left Editorial Column */}
        <div className="lg:col-span-5 z-10 py-6 lg:py-10">
          <p className="text-[11px] font-semibold tracking-[0.06em] uppercase text-[#5B5A57] mb-3">
            Smart Interior Architecture · Groq &amp; Flux.2
          </p>

          <h1 className="font-display text-[64px] sm:text-[84px] xl:text-[98px] font-extrabold leading-[0.88] tracking-[-0.05em] text-[#343434] mb-7">
            interia
          </h1>

          <div className="max-w-[360px] space-y-2.5 mb-8">
            <p className="text-[13px] font-semibold text-[#343434]">
              Studio Edition — AI Spatial Assistant
            </p>
            <p className="text-[13px] leading-[1.65] text-[#5B5A57]">
              Reimagine any room from a single photograph. Run structured Vision audits, receive
              tailored material &amp; paint plans, match curated references, and render
              photorealistic redesigns.
            </p>
          </div>

          {/* Circular Option Selectors */}
          <div className="space-y-5 max-w-[400px]">
            <OptionSelector
              label="room type"
              options={ROOM_OPTIONS}
              value={selectedRoom}
              onChange={setSelectedRoom}
            />

            <OptionSelector
              label="aesthetic"
              options={STYLE_OPTIONS}
              value={selectedStyle}
              onChange={setSelectedStyle}
            />

            <div className="border-t border-[#C7C5C0] pt-6 flex flex-wrap items-center gap-4">
              <button
                type="button"
                onClick={() => launchStudio()}
                className="w-full sm:w-[270px] bg-[#343434] hover:bg-[#222221] text-[#F5F4F2] text-[13px] font-medium tracking-[0.02em] py-4 px-7 transition-colors flex items-center justify-center gap-3 cursor-pointer"
              >
                <span>open design studio — ai</span>
                <ArrowRight className="w-4 h-4" strokeWidth={1.6} />
              </button>

              <Link
                to={isAuthenticated ? '/projects' : '/auth'}
                className="text-xs font-medium text-[#464543] hover:text-[#242423] border-b border-[#8D8B86] hover:border-[#242423] pb-0.5 transition-colors"
              >
                {isAuthenticated ? 'view saved projects' : 'sign in / register'}
              </Link>
            </div>
          </div>
        </div>

        {/* Right Interior Showcase Column */}
        <div className="lg:col-span-7 flex items-end justify-end relative mt-6 lg:mt-0">
          <div className="relative w-full max-w-[800px] ml-auto">
            <div className="overflow-hidden relative">
              <img
                src="/hero-room.jpg"
                alt="Minimalist Scandinavian interior preview"
                className="w-full h-auto max-h-[580px] object-cover object-center mix-blend-multiply opacity-95"
              />
              <div
                className="pointer-events-none absolute inset-0"
                style={{
                  background:
                    'linear-gradient(90deg, #E1E0DD 0%, rgba(225,224,221,0) 14%), linear-gradient(180deg, #E1E0DD 0%, rgba(225,224,221,0) 10%, rgba(225,224,221,0) 88%, #E1E0DD 100%)',
                }}
              />
            </div>

            <div className="hidden sm:flex items-center justify-between gap-6 mt-3 pt-3 border-t border-[#C7C5C0]/80 text-[11px] text-[#6E6D6A] tracking-[0.04em]">
              <span>
                PRESET · {selectedStyle.toUpperCase()} / {selectedRoom.toUpperCase()}
              </span>
              <span>PIPELINE · VISION → LLM → CLIP → FLUX.2</span>
            </div>
          </div>
        </div>
      </section>

      {/* 2. Curated Architectural Aesthetics Lookbook */}
      <section className="border-t border-[#C7C5C0] bg-[#E1E0DD] px-6 md:px-12 lg:px-16 py-16">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-10">
          <div>
            <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-1.5">
              curated room directions
            </p>
            <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#2F2F2E]">
              Select a starting palette &amp; spatial mood
            </h2>
          </div>
          <p className="text-xs text-[#6E6D6A] max-w-sm">
            Every preset pre-configures the AI design brief and image-to-image prompt inside your
            studio workspace.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {CURATED_PRESETS.map((preset) => (
            <div
              key={preset.code}
              className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 flex flex-col justify-between hover:border-[#343434] transition-colors"
            >
              <div>
                <div className="flex items-center justify-between text-[11px] uppercase tracking-widest text-[#706F6C] mb-4">
                  <span>{preset.code}</span>
                  <span>{preset.style}</span>
                </div>
                <h3 className="font-display text-lg font-bold text-[#242423] mb-2">
                  {preset.title}
                </h3>
                <p className="text-xs leading-relaxed text-[#5B5A57] mb-5">{preset.summary}</p>
              </div>

              <div className="space-y-4 pt-4 border-t border-[#C7C5C0]">
                <div className="flex items-center gap-2">
                  {preset.palette.map((hex) => (
                    <span
                      key={hex}
                      title={hex}
                      className="w-5 h-5 border border-[#C7C5C0]"
                      style={{ backgroundColor: hex }}
                    />
                  ))}
                  <span className="text-[10px] uppercase tracking-wider text-[#706F6C] ml-auto">
                    {preset.room}
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => launchStudio(preset.room, preset.style)}
                  className="w-full py-2.5 px-3 bg-[#E1E0DD] hover:bg-[#343434] hover:text-white border border-[#C7C5C0] hover:border-[#343434] text-xs font-medium tracking-wide transition-colors flex items-center justify-between cursor-pointer"
                >
                  <span>load in studio</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 3. Editorial 4-Step Pipeline Strip */}
      <section className="border-t border-[#C7C5C0] bg-[#EAE9E6] px-6 md:px-12 lg:px-16 py-16">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-10">
          <div>
            <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-1.5">
              workflow architecture
            </p>
            <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#2F2F2E]">
              Four modular stages from photograph to saved blueprint
            </h2>
          </div>
          <Link
            to="/process"
            className="text-xs font-medium text-[#343434] border-b border-[#343434] pb-0.5 self-start md:self-auto hover:opacity-75"
          >
            view backend diagnostics &amp; stack →
          </Link>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {PIPELINE_STEPS.map(({ step, title, desc, Icon }) => (
            <div
              key={step}
              className="bg-[#E1E0DD]/75 border border-[#C7C5C0] p-6 flex flex-col justify-between hover:bg-[#F3F2EF] transition-colors"
            >
              <div>
                <div className="flex items-center justify-between mb-5">
                  <span className="text-[11px] font-semibold tracking-widest text-[#706F6C]">
                    {step}
                  </span>
                  <Icon className="w-4 h-4 text-[#343434]" strokeWidth={1.6} />
                </div>
                <h3 className="font-display text-base font-bold text-[#242423] mb-2">{title}</h3>
                <p className="text-[13px] leading-relaxed text-[#5B5A57]">{desc}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Capabilities & Architectural Spec Block */}
      <section className="border-t border-[#C7C5C0] bg-[#E1E0DD] px-6 md:px-12 lg:px-16 py-16">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-5">
            <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C]">
              precision over guesswork
            </p>
            <h2 className="font-display text-3xl sm:text-4xl font-extrabold tracking-[-0.03em] text-[#343434]">
              Designed around real rooms, real dimensions, and real budgets.
            </h2>
            <p className="text-sm leading-relaxed text-[#5B5A57] max-w-xl">
              Instead of generic moodboards, Interia grounds every suggestion in your actual room
              layout—preserving architectural walls and windows while giving you actionable paint
              codes, lighting, textiles, and side-by-side visual comparisons.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
              {[
                { Icon: Palette, text: 'Wall paint hex codes & finish specs' },
                { Icon: SlidersHorizontal, text: 'Adjustable img2img strength (0.10–0.95)' },
                { Icon: Compass, text: 'CLIP + FAISS visual similarity matching' },
                { Icon: Check, text: 'User-scoped MongoDB project portfolio' },
              ].map(({ Icon, text }) => (
                <div
                  key={text}
                  className="bg-[#EAE9E6] border border-[#C7C5C0] px-4 py-3 flex items-center gap-3 text-xs text-[#2F2F2E]"
                >
                  <Icon className="w-4 h-4 text-[#343434] shrink-0" strokeWidth={1.6} />
                  <span>{text}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-6 bg-[#EAE9E6] border border-[#C7C5C0] p-8 sm:p-10 space-y-6">
            <div className="flex items-center justify-between border-b border-[#C7C5C0] pb-4">
              <span className="font-display text-xl font-bold text-[#242423]">
                Ready to redesign your space?
              </span>
              <span className="text-[11px] uppercase tracking-widest text-[#706F6C]">
                interia studio
              </span>
            </div>

            <p className="text-sm text-[#5B5A57] leading-relaxed">
              Create an account or sign in to upload your room photo, run Groq Vision analysis,
              generate structured recommendations, and save complete design dossiers.
            </p>

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => launchStudio()}
                className="bg-[#343434] hover:bg-[#222221] text-white text-xs uppercase tracking-[0.12em] px-6 py-3.5 inline-flex items-center gap-2 cursor-pointer"
              >
                <span>enter studio</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
              <Link
                to="/auth"
                className="border border-[#343434] text-[#343434] hover:bg-[#343434] hover:text-white text-xs uppercase tracking-[0.12em] px-6 py-3.5 transition-colors"
              >
                create account
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* 5. Minimalist Architectural Footer */}
      <footer className="border-t border-[#C7C5C0] bg-[#EAE9E6] px-6 md:px-12 lg:px-16 py-8">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-6">
          <div className="flex items-center gap-4">
            <span className="font-display text-lg font-extrabold tracking-[-0.04em] text-[#343434]">
              interia<sup className="text-[9px] font-semibold ml-0.5">TM</sup>
            </span>
            <span className="text-xs text-[#706F6C]">
              Smart Interior Design Assistant · FastAPI + React
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-6 text-xs text-[#5B5A57]">
            <Link to="/studio" className="hover:text-[#242423]">
              studio
            </Link>
            <Link to="/gallery" className="hover:text-[#242423]">
              similarity
            </Link>
            <Link to="/projects" className="hover:text-[#242423]">
              projects
            </Link>
            <Link to="/process" className="hover:text-[#242423]">
              process
            </Link>
            <span className="text-[11px] uppercase tracking-wider text-[#706F6C]">
              api: {health?.status || 'checking'}
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}

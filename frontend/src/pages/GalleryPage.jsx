import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Database, RefreshCw, Search, Sparkles } from 'lucide-react';
import { similarityApi, uploadsApi } from '../api/endpoints';
import { formatApiError, resolveMediaUrl } from '../utils/formatters';
import StatusAlert from '../components/StatusAlert';

export default function GalleryPage() {
  const [uploads, setUploads] = useState([]);
  const [selectedImageId, setSelectedImageId] = useState('');
  const [topK, setTopK] = useState(6);
  const [styleFilter, setStyleFilter] = useState('');
  const [roomTypeFilter, setRoomTypeFilter] = useState('');

  const [loadingUploads, setLoadingUploads] = useState(true);
  const [searching, setSearching] = useState(false);
  const [reindexing, setReindexing] = useState(false);
  const [searchResult, setSearchResult] = useState(null);
  const [status, setStatus] = useState({ type: '', message: '' });

  useEffect(() => {
    let active = true;
    uploadsApi
      .listUploads()
      .then((list) => {
        if (!active) return;
        setUploads(list || []);
        if (list?.length > 0) {
          setSelectedImageId(list[0].image_id);
        }
      })
      .catch((err) => {
        if (active) setStatus({ type: 'error', message: formatApiError(err) });
      })
      .finally(() => {
        if (active) setLoadingUploads(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSearch = async (e) => {
    e?.preventDefault();
    if (!selectedImageId) {
      setStatus({ type: 'warning', message: 'Upload a room image in the Studio first to run similarity search.' });
      return;
    }
    setSearching(true);
    setStatus({ type: '', message: '' });
    try {
      const res = await similarityApi.search({
        image_id: selectedImageId,
        top_k: Number(topK),
        style_filter: styleFilter.trim() || null,
        room_type_filter: roomTypeFilter.trim() || null,
      });
      setSearchResult(res);
      if (res.message) {
        setStatus({ type: 'info', message: res.message });
      }
    } catch (err) {
      setStatus({ type: 'error', message: formatApiError(err) });
    } finally {
      setSearching(false);
    }
  };

  const handleReindex = async () => {
    setReindexing(true);
    setStatus({ type: '', message: '' });
    try {
      const res = await similarityApi.reindex();
      setStatus({
        type: 'success',
        message: `FAISS index rebuilt: ${res.total_indexed} reference images indexed with ${res.clip_model}.`,
      });
    } catch (err) {
      setStatus({ type: 'error', message: formatApiError(err) });
    } finally {
      setReindexing(false);
    }
  };

  const selectedUpload = uploads.find((u) => u.image_id === selectedImageId);

  return (
    <div className="flex-1 px-6 md:px-12 lg:px-16 py-10 max-w-7xl w-full mx-auto">
      <div className="mb-8 pb-6 border-b border-[#C7C5C0] flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-1.5">
            clip + faiss cosine retrieval
          </p>
          <h1 className="font-display text-4xl sm:text-5xl font-extrabold tracking-[-0.04em] text-[#343434]">
            visual similarity
          </h1>
        </div>

        <button
          type="button"
          onClick={handleReindex}
          disabled={reindexing}
          className="inline-flex items-center gap-2 border border-[#343434] px-4 py-2.5 text-xs uppercase tracking-[0.1em] hover:bg-[#343434] hover:text-white transition-colors cursor-pointer self-start"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${reindexing ? 'animate-spin' : ''}`} />
          <span>{reindexing ? 'rebuilding faiss index...' : 'rebuild reference index'}</span>
        </button>
      </div>

      <StatusAlert
        type={status.type}
        message={status.message}
        onDismiss={() => setStatus({ type: '', message: '' })}
        className="mb-6"
      />

      {loadingUploads ? (
        <div className="py-16 text-center text-xs uppercase tracking-widest text-[#706F6C]">
          Loading your room uploads...
        </div>
      ) : uploads.length === 0 ? (
        <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-10 text-center space-y-4">
          <Sparkles className="w-6 h-6 mx-auto text-[#343434]" />
          <h2 className="font-display text-xl font-bold text-[#242423]">No uploaded room images yet</h2>
          <p className="text-sm text-[#5B5A57] max-w-md mx-auto">
            Upload a room photograph inside the Design Studio first, then search visually similar
            interiors from the reference library.
          </p>
          <Link
            to="/studio"
            className="inline-block bg-[#343434] text-white text-xs uppercase tracking-[0.12em] px-6 py-3"
          >
            go to design studio
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          {/* Search Controls Sidebar */}
          <form
            onSubmit={handleSearch}
            className="lg:col-span-4 bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-5 self-start"
          >
            <div>
              <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-2">
                Query Room Image
              </label>
              <select
                value={selectedImageId}
                onChange={(e) => setSelectedImageId(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2.5 text-sm focus:outline-none focus:border-[#343434]"
              >
                {uploads.map((img) => (
                  <option key={img.image_id} value={img.image_id}>
                    {img.original_filename} ({img.width}×{img.height})
                  </option>
                ))}
              </select>
            </div>

            {selectedUpload && (
              <div className="border border-[#C7C5C0] bg-[#D8D6D1] overflow-hidden">
                <img
                  src={resolveMediaUrl(selectedUpload.image_url || selectedUpload.relative_path)}
                  alt={selectedUpload.original_filename}
                  className="w-full h-44 object-cover"
                />
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-1.5">
                  Top Results (1–20)
                </label>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={topK}
                  onChange={(e) => setTopK(e.target.value)}
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-1.5">
                  Room Filter
                </label>
                <input
                  type="text"
                  placeholder="e.g. bedroom"
                  value={roomTypeFilter}
                  onChange={(e) => setRoomTypeFilter(e.target.value)}
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-1.5">
                Style Filter (Optional)
              </label>
              <input
                type="text"
                placeholder="e.g. Scandinavian, Modern"
                value={styleFilter}
                onChange={(e) => setStyleFilter(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
              />
            </div>

            <button
              type="submit"
              disabled={searching}
              className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.12em] py-3.5 px-5 flex items-center justify-center gap-2 cursor-pointer"
            >
              <Search className="w-3.5 h-3.5" />
              <span>{searching ? 'computing clip match...' : 'find similar references'}</span>
            </button>
          </form>

          {/* Results Grid */}
          <div className="lg:col-span-8">
            {!searchResult ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-12 text-center">
                <Database className="w-6 h-6 mx-auto text-[#706F6C] mb-3" />
                <p className="text-sm text-[#5B5A57]">
                  Select one of your uploaded rooms and run a CLIP + FAISS search to discover visually
                  aligned reference interiors.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#5B5A57] pb-2 border-b border-[#C7C5C0]">
                  <span>
                    Model: <strong className="text-[#242423]">{searchResult.clip_model}</strong>
                  </span>
                  <span>
                    Indexed library: <strong className="text-[#242423]">{searchResult.total_indexed}</strong>{' '}
                    · Returned: <strong className="text-[#242423]">{searchResult.results?.length || 0}</strong>
                  </span>
                </div>

                {searchResult.results?.length === 0 ? (
                  <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-8 text-center text-sm text-[#5B5A57]">
                    No matching references found. Try clearing filters or clicking{' '}
                    <strong>Rebuild Reference Index</strong>.
                  </div>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
                    {searchResult.results.map((item) => (
                      <div
                        key={item.reference_id}
                        className="bg-[#EAE9E6] border border-[#C7C5C0] overflow-hidden flex flex-col"
                      >
                        <div className="relative h-52 bg-[#D8D6D1]">
                          <img
                            src={resolveMediaUrl(item.image_url || item.relative_path)}
                            alt={item.title}
                            className="w-full h-full object-cover"
                          />
                          <span className="absolute top-3 right-3 bg-[#242423]/85 text-white text-[11px] font-medium px-2.5 py-1">
                            {(item.similarity_score * 100).toFixed(1)}% match
                          </span>
                        </div>
                        <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
                          <div>
                            <div className="flex items-center justify-between gap-2 text-[11px] uppercase tracking-wider text-[#706F6C] mb-1">
                              <span>{item.room_category || item.room_type || 'Interior'}</span>
                              {item.style && <span>{item.style}</span>}
                            </div>
                            <h3 className="font-display text-base font-bold text-[#242423]">
                              {item.title}
                            </h3>
                            {item.description && (
                              <p className="text-xs text-[#5B5A57] mt-1 line-clamp-2">
                                {item.description}
                              </p>
                            )}
                          </div>
                          {item.tags?.length > 0 && (
                            <div className="flex flex-wrap gap-1.5">
                              {item.tags.slice(0, 4).map((tag) => (
                                <span
                                  key={tag}
                                  className="text-[10px] uppercase tracking-wider px-2 py-0.5 bg-[#E1E0DD] border border-[#C7C5C0] text-[#464543]"
                                >
                                  {tag}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

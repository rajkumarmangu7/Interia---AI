export default function OptionSelector({ label, options, value, onChange }) {
  return (
    <div>
      {label && (
        <p className="text-[12px] text-[#9A9894] mb-3 tracking-[0.02em]">{label}</p>
      )}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2.5">
        {options.map((opt) => {
          const optValue = typeof opt === 'string' ? opt : opt.value;
          const optLabel = typeof opt === 'string' ? opt : opt.label;
          const selected = value === optValue;
          return (
            <button
              key={optValue}
              type="button"
              onClick={() => onChange(optValue)}
              className="inline-flex items-center gap-2.5 text-[13px] text-[#2F2F2E] hover:text-black transition-colors cursor-pointer group"
            >
              <span
                className={`w-[15px] h-[15px] rounded-full border transition-all flex items-center justify-center ${
                  selected
                    ? 'border-[#242423] border-[1.75px]'
                    : 'border-[#555451] group-hover:border-[#242423]'
                }`}
              >
                {selected && <span className="w-[7px] h-[7px] rounded-full bg-[#242423]" />}
              </span>
              <span className={selected ? 'font-semibold text-[#242423]' : 'font-normal'}>
                {optLabel}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

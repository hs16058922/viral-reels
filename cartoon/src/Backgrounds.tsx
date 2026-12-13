import React from "react";
import { shade } from "./Puppet";
import type { Setting } from "./types";

// Flat-cartoon Indian settings on a 1080x1920 canvas. Characters stand on FLOOR_Y.
export const W = 1080;
export const H = 1920;
export const FLOOR_Y = 1480;

export const PLACES = [
  "living_room", "kitchen", "classroom", "office", "chai_stall", "park", "hospital", "kirana_shop", "wedding",
  "bus_stop", "police_station", "gym", "doctor_clinic", "train_coach", "rooftop", "heaven_gate", "haunted_house",
] as const;

const Window: React.FC<{ x: number; y: number; w: number; h: number; time: Setting["time"]; curtain: string }> = ({ x, y, w, h, time, curtain }) => (
  <g>
    <rect x={x} y={y} width={w} height={h} fill={time === "night" ? "#18234a" : time === "evening" ? "#f7a76c" : "#9fd8ff"} stroke="#6b4a2b" strokeWidth={14} />
    {time === "night" ? <circle cx={x + w * 0.7} cy={y + h * 0.3} r={34} fill="#fdf3c4" /> : <circle cx={x + w * 0.3} cy={y + h * 0.35} r={40} fill={time === "evening" ? "#ff7b3a" : "#fff3a0"} />}
    <path d={`M ${x + w / 2} ${y} V ${y + h} M ${x} ${y + h / 2} H ${x + w}`} stroke="#6b4a2b" strokeWidth={8} />
    <path d={`M ${x - 30} ${y - 20} Q ${x + 40} ${y + h / 2} ${x + 10} ${y + h + 30} L ${x - 30} ${y + h + 30} Z`} fill={curtain} />
    <path d={`M ${x + w + 30} ${y - 20} Q ${x + w - 40} ${y + h / 2} ${x + w - 10} ${y + h + 30} L ${x + w + 30} ${y + h + 30} Z`} fill={curtain} />
  </g>
);

const Sky: React.FC<{ time: Setting["time"] }> = ({ time }) => {
  const [a, b] = time === "night" ? ["#0d1640", "#2a3a7a"] : time === "evening" ? ["#ff9a5a", "#ffd9a0"] : ["#5ec2ff", "#c9ecff"];
  return (
    <g>
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={a} />
          <stop offset="1" stopColor={b} />
        </linearGradient>
      </defs>
      <rect width={W} height={FLOOR_Y} fill="url(#sky)" />
      {time === "night" ? (
        <g>
          <circle cx={820} cy={300} r={70} fill="#fdf3c4" />
          {[...Array(24)].map((_, i) => (
            <circle key={i} cx={(i * 397) % W} cy={80 + ((i * 211) % 700)} r={3} fill="#fff" opacity={0.8} />
          ))}
        </g>
      ) : (
        <g>
          <circle cx={830} cy={290} r={80} fill={time === "evening" ? "#ff6a2a" : "#fff3a0"} />
          {[0, 1].map((i) => (
            <g key={i} fill="#fff" opacity={0.85} transform={`translate(${160 + i * 420} ${220 + i * 140})`}>
              <ellipse cx={0} cy={0} rx={90} ry={40} />
              <ellipse cx={60} cy={-20} rx={70} ry={45} />
              <ellipse cx={-60} cy={-10} rx={60} ry={35} />
            </g>
          ))}
        </g>
      )}
    </g>
  );
};

const Floor: React.FC<{ color: string; tiles?: boolean }> = ({ color, tiles }) => (
  <g>
    <rect y={FLOOR_Y - 20} width={W} height={H - FLOOR_Y + 20} fill={color} />
    {tiles &&
      [...Array(8)].map((_, i) => <path key={i} d={`M ${i * 160 - 200} ${H} L ${i * 140 + 40} ${FLOOR_Y - 20}`} stroke={shade(color, -0.15)} strokeWidth={4} />)}
    <rect y={FLOOR_Y - 26} width={W} height={12} fill={shade(color, -0.25)} />
  </g>
);

// Signs hang above the characters' heads (y 500-1000 is where heads and faces are).
const Sign: React.FC<{ x: number; y: number; w: number; text?: string; bg: string; fg: string; font: string }> = ({ x, y: y0, w, text, bg, fg, font }) => {
  const y = y0 >= 400 ? 370 : y0;
  return text ? (
    <g>
      <rect x={x} y={y} width={w} height={110} rx={14} fill={bg} stroke={shade(bg, -0.35)} strokeWidth={8} />
      <text x={x + w / 2} y={y + 76} textAnchor="middle" fontFamily={font} fontWeight={800} fontSize={60} fill={fg}>
        {text}
      </text>
    </g>
  ) : null;
};

export const Background: React.FC<{ s: Setting; font: string }> = ({ s, font }) => {
  const wall = s.wall ?? "#f3d9a4";
  const acc = s.accent ?? "#c0392b";
  const t = s.time;
  switch (s.place) {
    case "living_room":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={wall} />
          <Window x={120} y={330} w={360} h={420} time={t} curtain={acc} />
          <rect x={640} y={380} width={300} height={200} rx={10} fill="#222" stroke="#555" strokeWidth={12} />
          <rect x={700} y={580} width={180} height={20} fill="#555" />
          <rect x={560} y={1060} width={480} height={300} rx={40} fill={shade(acc, -0.1)} />
          <rect x={580} y={980} width={440} height={140} rx={40} fill={acc} />
          <rect x={590} y={1340} width={30} height={60} fill="#5a3a1e" />
          <rect x={1000} y={1340} width={30} height={60} fill="#5a3a1e" />
          <circle cx={300} cy={160} r={60} fill="#fff" stroke="#6b4a2b" strokeWidth={10} />
          <path d="M 300 160 L 300 120 M 300 160 L 330 170" stroke="#333" strokeWidth={6} />
          <Floor color="#c98f5a" />
        </g>
      );
    case "kitchen":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={wall} />
          {[...Array(7)].map((_, i) =>
            [...Array(4)].map((_, j) => <rect key={`${i}-${j}`} x={i * 160} y={820 + j * 90} width={156} height={86} fill="#fff" opacity={0.55} />),
          )}
          <rect x={0} y={1180} width={W} height={60} fill="#7a7a7a" />
          <rect x={0} y={1240} width={W} height={240} fill="#8b5a2b" />
          <rect x={620} y={1120} width={260} height={60} rx={10} fill="#333" />
          <ellipse cx={750} cy={1100} rx={110} ry={30} fill="#b0b0b0" />
          <rect x={660} y={1010} width={180} height={90} rx={12} fill="#9a9a9a" />
          {[...Array(5)].map((_, i) => (
            <rect key={i} x={90 + i * 120} y={420} width={80} height={110} rx={12} fill={["#e74c3c", "#f1c40f", "#27ae60", "#e67e22", "#8e44ad"][i]} />
          ))}
          <rect x={60} y={530} width={640} height={20} fill="#6b4a2b" />
          <Floor color="#d7d0c4" tiles />
        </g>
      );
    case "classroom":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={wall} />
          <rect x={90} y={300} width={900} height={500} rx={14} fill="#1f5a3d" stroke="#6b4a2b" strokeWidth={22} />
          <text x={540} y={590} textAnchor="middle" fontFamily={font} fontSize={90} fill="#f5f5f5" opacity={0.92}>
            {s.sign_text ?? "आज का पाठ"}
          </text>
          <rect x={120} y={1180} width={360} height={40} fill="#8b5a2b" />
          <rect x={140} y={1220} width={24} height={240} fill="#5a3a1e" />
          <rect x={440} y={1220} width={24} height={240} fill="#5a3a1e" />
          <circle cx={900} cy={180} r={55} fill="#fff" stroke="#333" strokeWidth={8} />
          <Floor color="#b9a27e" />
        </g>
      );
    case "office":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={wall ?? "#dfe6ee"} />
          <Window x={640} y={260} w={340} h={380} time={t} curtain="#8aa1b8" />
          <rect x={60} y={900} width={520} height={30} fill="#6d7b8a" />
          <rect x={160} y={720} width={300} height={180} rx={10} fill="#222" />
          <rect x={290} y={900} width={40} height={0} fill="#555" />
          <rect x={80} y={930} width={20} height={540} fill="#4a5560" />
          <rect x={540} y={930} width={20} height={540} fill="#4a5560" />
          <rect x={860} y={1060} width={120} height={400} rx={20} fill="#cfe8ff" stroke="#8aa1b8" strokeWidth={6} />
          <circle cx={120} cy={640} r={50} fill="#2e8b57" />
          <rect x={95} y={680} width={50} height={60} fill="#8b5a2b" />
          <Sign x={330} y={150} w={420} text={s.sign_text} bg="#fff" fg="#223" font={font} />
          <Floor color="#9aa5b1" tiles />
        </g>
      );
    case "chai_stall":
    case "bus_stop":
    case "rooftop":
      return (
        <g>
          <Sky time={t} />
          {[...Array(6)].map((_, i) => (
            <rect key={i} x={i * 190 - 20} y={700 + ((i * 97) % 240)} width={180} height={800} fill={shade(["#d98c5f", "#8fa8c8", "#c7b07a", "#9b7cb6"][i % 4], t === "night" ? -0.55 : -0.05)} />
          ))}
          {s.place === "chai_stall" && (
            <g>
              <rect x={560} y={980} width={480} height={500} fill="#8b5a2b" />
              <path d="M 520 980 L 1080 980 L 1080 900 L 560 880 Z" fill={acc} />
              {[0, 1, 2, 3, 4].map((i) => (
                <path key={i} d={`M ${560 + i * 104} 980 q 52 50 104 0`} fill={i % 2 ? "#fff" : acc} />
              ))}
              <ellipse cx={720} cy={960} rx={60} ry={20} fill="#555" />
              <path d="M 680 960 Q 680 880 720 870 Q 760 880 760 960 Z" fill="#b87333" />
              {[0, 1, 2].map((i) => (
                <rect key={i} x={830 + i * 60} y={935} width={36} height={45} rx={6} fill="#f5e6c8" />
              ))}
              <Sign x={600} y={760} w={420} text={s.sign_text ?? "चाय ₹10"} bg="#ffd23f" fg="#7a1f1f" font={font} />
            </g>
          )}
          {s.place === "bus_stop" && (
            <g>
              <rect x={600} y={900} width={20} height={580} fill="#555" />
              <rect x={1000} y={900} width={20} height={580} fill="#555" />
              <rect x={580} y={880} width={460} height={40} fill="#2a7ab0" />
              <rect x={640} y={1260} width={360} height={30} fill="#888" />
              <Sign x={620} y={740} w={400} text={s.sign_text ?? "बस स्टॉप"} bg="#2a7ab0" fg="#fff" font={font} />
            </g>
          )}
          {s.place === "rooftop" && (
            <g>
              <rect x={0} y={1300} width={W} height={60} fill="#bbb" />
              <path d="M 60 1100 L 1020 1100" stroke="#777" strokeWidth={4} />
              {[0, 1, 2].map((i) => (
                <rect key={i} x={160 + i * 260} y={1100} width={120} height={150} fill={["#e74c3c", "#3498db", "#f1c40f"][i]} />
              ))}
              <rect x={820} y={980} width={180} height={200} rx={20} fill="#2c3e50" />
            </g>
          )}
          <Floor color={s.place === "rooftop" ? "#c9c2b8" : "#8a8a8a"} />
        </g>
      );
    case "park":
      return (
        <g>
          <Sky time={t} />
          {[80, 860].map((x, i) => (
            <g key={i}>
              <rect x={x + 40} y={900} width={60} height={580} fill="#7a4a24" />
              <circle cx={x + 70} cy={850} r={170} fill={t === "night" ? "#1d4a2a" : "#3aa55a"} />
              <circle cx={x - 20} cy={950} r={110} fill={t === "night" ? "#1d4a2a" : "#2f9150"} />
            </g>
          ))}
          <rect x={380} y={1290} width={360} height={30} fill="#8b5a2b" />
          <rect x={380} y={1230} width={360} height={24} fill="#8b5a2b" />
          <Floor color={t === "night" ? "#2d5a32" : "#62c06a"} />
        </g>
      );
    case "hospital":
    case "doctor_clinic":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={s.wall ?? "#dff1f7"} />
          <rect x={430} y={160} width={220} height={220} rx={20} fill="#fff" />
          <rect x={510} y={190} width={60} height={160} fill="#e53935" />
          <rect x={460} y={240} width={160} height={60} fill="#e53935" />
          {s.place === "hospital" ? (
            <g>
              <rect x={600} y={1150} width={440} height={60} rx={10} fill="#fff" stroke="#9bb" strokeWidth={6} />
              <rect x={600} y={1060} width={90} height={110} rx={20} fill="#f6f6f6" stroke="#9bb" strokeWidth={6} />
              <rect x={620} y={1210} width={16} height={260} fill="#9aa" />
              <rect x={1000} y={1210} width={16} height={260} fill="#9aa" />
              <rect x={940} y={700} width={10} height={450} fill="#9aa" />
              <rect x={905} y={700} width={80} height={110} rx={20} fill="#cfefff" stroke="#9aa" strokeWidth={5} />
            </g>
          ) : (
            <g>
              <rect x={640} y={1060} width={360} height={30} fill="#8b5a2b" />
              <rect x={660} y={1090} width={20} height={380} fill="#5a3a1e" />
              <rect x={960} y={1090} width={20} height={380} fill="#5a3a1e" />
              <rect x={700} y={420} width={260} height={360} rx={10} fill="#fff" stroke="#bbb" strokeWidth={6} />
              {[0, 1, 2, 3, 4].map((i) => (
                <text key={i} x={830} y={490 + i * 62} textAnchor="middle" fontFamily="sans-serif" fontWeight={700} fontSize={50 - i * 7} fill="#333">
                  {["E", "F P", "T O Z", "L P E D", "P E C F D"][i]}
                </text>
              ))}
            </g>
          )}
          <Sign x={60} y={420} w={420} text={s.sign_text} bg="#fff" fg="#1565c0" font={font} />
          <Floor color="#cfd8dc" tiles />
        </g>
      );
    case "kirana_shop":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={wall} />
          {[0, 1, 2, 3].map((row) => (
            <g key={row}>
              <rect x={60} y={420 + row * 190} width={960} height={18} fill="#6b4a2b" />
              {[...Array(9)].map((_, i) => (
                <rect key={i} x={80 + i * 104} y={330 + row * 190} width={84} height={90} rx={8} fill={["#e74c3c", "#f39c12", "#27ae60", "#2980b9", "#8e44ad", "#16a085", "#d35400", "#c0392b", "#f1c40f"][(i + row * 2) % 9]} />
              ))}
            </g>
          ))}
          <rect x={0} y={1160} width={W} height={320} fill="#8b5a2b" />
          <rect x={0} y={1140} width={W} height={30} fill="#a0703c" />
          <Sign x={240} y={120} w={600} text={s.sign_text ?? "शर्मा किराना स्टोर"} bg="#ffd23f" fg="#7a1f1f" font={font} />
          <Floor color="#b0916a" />
        </g>
      );
    case "wedding":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={t === "night" ? "#3a1d4a" : "#ffe9c7"} />
          {[...Array(9)].map((_, i) => (
            <g key={i}>
              <path d={`M ${i * 135} 0 V ${260 + (i % 2) * 80}`} stroke="#2e7d32" strokeWidth={4} />
              {[...Array(6)].map((_, j) => (
                <circle key={j} cx={i * 135} cy={30 + j * (40 + (i % 2) * 13)} r={18} fill={j % 2 ? "#ff9800" : "#ffc107"} />
              ))}
            </g>
          ))}
          <path d="M 0 420 Q 270 520 540 420 T 1080 420" stroke="#333" strokeWidth={3} fill="none" />
          {[...Array(14)].map((_, i) => (
            <circle key={i} cx={40 + i * 75} cy={440 + 40 * Math.sin((i / 13) * Math.PI * 2)} r={10} fill={["#ff5252", "#ffeb3b", "#69f0ae", "#40c4ff"][i % 4]} />
          ))}
          <rect x={260} y={900} width={560} height={330} rx={30} fill="#b71c1c" />
          <rect x={300} y={860} width={480} height={80} rx={30} fill="#e53935" />
          <Sign x={260} y={620} w={560} text={s.sign_text ?? "शादी मुबारक"} bg="#ffd700" fg="#8b0000" font={font} />
          <Floor color="#c62828" />
        </g>
      );
    case "police_station":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={s.wall ?? "#d7ccb0"} />
          <rect x={600} y={300} width={400} height={500} fill="#555" />
          {[...Array(6)].map((_, i) => (
            <rect key={i} x={620 + i * 64} y={300} width={14} height={500} fill="#999" />
          ))}
          <rect x={60} y={1100} width={560} height={40} fill="#6b4a2b" />
          <rect x={80} y={1140} width={520} height={330} fill="#7a5530" />
          <rect x={120} y={1040} width={140} height={60} fill="#eee" />
          <Sign x={80} y={300} w={460} text={s.sign_text ?? "पुलिस थाना"} bg="#1a237e" fg="#fff" font={font} />
          <Floor color="#9e9e9e" tiles />
        </g>
      );
    case "gym":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={s.wall ?? "#37474f"} />
          <rect x={60} y={260} width={960} height={420} fill="#90a4ae" opacity={0.4} />
          {[0, 1].map((i) => (
            <g key={i} transform={`translate(${200 + i * 600} 1300)`}>
              <rect x={-150} y={-8} width={300} height={16} fill="#999" />
              <rect x={-180} y={-60} width={40} height={120} rx={8} fill="#222" />
              <rect x={140} y={-60} width={40} height={120} rx={8} fill="#222" />
            </g>
          ))}
          <Sign x={240} y={100} w={600} text={s.sign_text ?? "पावर जिम"} bg="#ff3d00" fg="#fff" font={font} />
          <Floor color="#263238" />
        </g>
      );
    case "train_coach":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={s.wall ?? "#5b8db8"} />
          {[0, 1].map((i) => (
            <g key={i}>
              <rect x={90 + i * 520} y={380} width={380} height={300} rx={30} fill={t === "night" ? "#0d1640" : "#bfe6ff"} stroke="#2c3e50" strokeWidth={14} />
              {[0, 1, 2, 3].map((j) => (
                <rect key={j} x={100 + i * 520} y={400 + j * 70} width={360} height={10} fill="#2c3e50" opacity={0.7} />
              ))}
            </g>
          ))}
          <rect x={0} y={1060} width={W} height={60} fill="#1e5a8a" />
          <rect x={0} y={760} width={W} height={30} fill="#1e5a8a" />
          <Floor color="#7f8c8d" />
        </g>
      );
    case "heaven_gate":
      return (
        <g>
          <defs>
            <linearGradient id="heaven" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#ffe8a3" />
              <stop offset="1" stopColor="#bfe3ff" />
            </linearGradient>
          </defs>
          <rect width={W} height={FLOOR_Y} fill="url(#heaven)" />
          {[...Array(10)].map((_, i) => (
            <path key={i} d={`M 540 520 L ${i * 120 - 60} 0`} stroke="#fff6cc" strokeWidth={40} opacity={0.35} />
          ))}
          <rect x={250} y={420} width={60} height={900} fill="#f2c230" stroke="#a87b00" strokeWidth={6} />
          <rect x={770} y={420} width={60} height={900} fill="#f2c230" stroke="#a87b00" strokeWidth={6} />
          <path d="M 250 430 Q 540 180 830 430" stroke="#f2c230" strokeWidth={40} fill="none" />
          {[...Array(8)].map((_, i) => (
            <rect key={i} x={330 + i * 55} y={560} width={12} height={760} fill="#e6b422" />
          ))}
          <rect x={660} y={1120} width={300} height={40} rx={8} fill="#8b5a2b" />
          <rect x={700} y={1070} width={150} height={56} rx={6} fill="#c0392b" />
          <rect x={680} y={1160} width={20} height={300} fill="#5a3a1e" />
          <rect x={920} y={1160} width={20} height={300} fill="#5a3a1e" />
          <Sign x={290} y={270} w={500} text={s.sign_text ?? "स्वर्ग द्वार"} bg="#fff6cc" fg="#a87b00" font={font} />
          <rect y={FLOOR_Y - 20} width={W} height={H - FLOOR_Y + 20} fill="#ffffff" />
          {[...Array(9)].map((_, i) => (
            <circle key={i} cx={i * 135} cy={FLOOR_Y - 10 + (i % 2) * 20} r={90} fill="#ffffff" />
          ))}
        </g>
      );
    case "haunted_house":
      return (
        <g>
          <rect width={W} height={FLOOR_Y} fill={s.wall ?? "#2b1d3a"} />
          {[...Array(12)].map((_, i) => (
            <rect key={i} x={i * 95} y={0} width={4} height={FLOOR_Y} fill="#000" opacity={0.15} />
          ))}
          <rect x={160} y={300} width={340} height={440} fill="#0d1640" stroke="#3b2a1a" strokeWidth={16} />
          <circle cx={380} cy={420} r={60} fill="#e8f0c0" />
          <path d="M 170 320 L 300 470 L 260 560 L 380 720" stroke="#3b2a1a" strokeWidth={6} fill="none" />
          <rect x={660} y={320} width={240} height={300} fill="#5a3a1e" stroke="#a87b00" strokeWidth={14} />
          <circle cx={780} cy={440} r={60} fill="#c9a27e" />
          <rect x={740} y={500} width={80} height={110} fill="#3b2a1a" />
          <path d="M 0 0 L 220 0 Q 120 60 0 200 Z M 0 0 L 160 120 M 0 0 L 70 180 M 30 60 Q 100 70 120 30" stroke="#cfcfcf" strokeWidth={3} fill="none" opacity={0.6} />
          <path d={`M ${W} 0 L ${W - 220} 0 Q ${W - 120} 60 ${W} 200 Z M ${W} 0 L ${W - 160} 120`} stroke="#cfcfcf" strokeWidth={3} fill="none" opacity={0.6} />
          <rect x={600} y={1200} width={360} height={40} fill="#3b2a1a" />
          <rect x={770} y={1110} width={22} height={90} fill="#f5f0e0" />
          <path d="M 781 1110 q -14 -30 0 -50 q 14 20 0 50" fill="#ffb300" />
          <circle cx={781} cy={1080} r={70} fill="#ffb300" opacity={0.15} />
          <Floor color="#3a2a22" />
        </g>
      );
  }
  return (
    <g>
      <rect width={W} height={FLOOR_Y} fill={wall} />
      <Floor color="#c98f5a" />
    </g>
  );
};

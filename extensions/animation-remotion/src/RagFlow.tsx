import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { Palette } from "./AnnotationCard";

export type RagProps = {
  title: string;
  nodes: string[];
  caption: string;
  durationSeconds?: number;
  palette: Palette;
  // Optional reviewed notes and relative speaking time across ordered states.
  focusNotes?: string[];
  focusWeights?: number[];
};

// The diagram labels and their positions never change. The frame number and
// reviewed weights alone select which relation the viewer should examine.
import {flowPhaseAt} from "./flowTiming";

export const RagFlow: React.FC<RagProps> = ({ title, nodes, caption, palette, focusNotes, focusWeights }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, width, height } = useVideoConfig();
  const font = '"Noto Sans CJK SC", "Microsoft YaHei", sans-serif';
  const weights = focusWeights && focusWeights.length === nodes.length &&
    focusWeights.every(v => Number.isFinite(v) && v > 0) ? focusWeights : nodes.map(() => 1);
  const {index: active, local} = flowPhaseAt(frame, durationInFrames, weights);
  const accent = palette.accent;
  const surface = palette.surface || "#FFFFFF";
  const stepH = Math.min(144, Math.floor((height * 0.46) / nodes.length));
  const note = focusNotes && focusNotes.length === nodes.length ? focusNotes[active] : "";
  const activeAlpha = interpolate(local, [0, 0.22, 1], [0.78, 1, 1],
    {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  const contentWidth = width - 144;
  return (
    <AbsoluteFill style={{ backgroundColor: surface, color: palette.ink,
      fontFamily: font, padding: "86px 72px 120px" }}>
      <div style={{height:260, width:contentWidth, borderTop:"4px solid "+palette.ink,
        paddingTop:24, boxSizing:"border-box"}}>
        <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",
          fontSize:24, fontWeight:600, letterSpacing:3}}>
          <span>原理 / 步骤</span>
          <span style={{color:palette.sub||palette.ink}}>{String(active+1).padStart(2,"0")} / {String(nodes.length).padStart(2,"0")}</span>
        </div>
        <div style={{fontSize:title.length>25?48:62,fontWeight:700,lineHeight:1.15,marginTop:26,
          overflowWrap:"anywhere"}}>{title}</div>
      </div>
      <div style={{position:"absolute",left:72,right:72,top:height*0.22,
        height:stepH*nodes.length}}>
        <div style={{position:"absolute",left:31,top:stepH/2,
          height:stepH*(nodes.length-1),width:3,background:palette.ink,opacity:0.18}}/>
        <div style={{position:"absolute",left:29,top:stepH/2,
          height:stepH*Math.min(active+local,nodes.length-1),width:7,background:accent}}/>
        {nodes.map((node, i) => {
          const focused = i===active;
          const complete = i < active;
          return <div key={i} style={{position:"absolute",top:i*stepH,height:stepH,
            left:0,right:0,display:"flex",alignItems:"center"}}>
            <div style={{width:64,height:64,borderRadius:"50%",flexShrink:0,
              background:focused?accent:complete?palette.ink:surface,
              border:"3px solid "+(focused?accent:palette.ink),boxSizing:"border-box",
              color:complete?surface:palette.ink,display:"flex",alignItems:"center",
              justifyContent:"center",fontSize:25,fontWeight:700}}>
              {String(i+1).padStart(2,"0")}
            </div>
            <div style={{marginLeft:32,padding:"14px 16px",flex:1,
              borderBottom:focused?"3px solid "+accent:"3px solid transparent",
              opacity:focused?activeAlpha:0.78,fontWeight:focused?700:500,
              fontSize:Math.min(nodes.length>6?39:46,node.length>24?32:46),lineHeight:1.12,
              overflowWrap:"anywhere"}}>{node}</div>
          </div>;
        })}
      </div>
      <div style={{position:"absolute",left:72,right:72,bottom:height*0.17,
        borderTop:"2px solid "+palette.ink,paddingTop:24,minHeight:168}}>
        <div style={{fontSize:24,fontWeight:700,marginBottom:12}}>当前步骤</div>
        <div style={{fontSize:42,fontWeight:600,lineHeight:1.18,overflowWrap:"anywhere"}}>{nodes[active]}</div>
        {note ? <div style={{fontSize:30,color:palette.sub||palette.ink,marginTop:10,lineHeight:1.25}}>{note}</div> : null}
      </div>
      <div style={{position:"absolute",left:72,right:72,bottom:height*0.11,
        fontSize:28,color:palette.sub||palette.ink,lineHeight:1.25}}>{caption}</div>
    </AbsoluteFill>
  );
};

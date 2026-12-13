import { ReactNode, useEffect } from "react";
import { View, Pressable, StyleProp, ViewStyle } from "react-native";
import {
  Canvas,
  Group,
  RoundedRect,
  Shadow,
  SweepGradient,
  RadialGradient,
  LinearGradient,
  vec,
  rect,
  rrect,
} from "@shopify/react-native-skia";
import {
  useSharedValue,
  useDerivedValue,
  withRepeat,
  withTiming,
  Easing,
  cancelAnimation,
} from "react-native-reanimated";

/*
  glass-button-v2.html 효과를 앱으로 옮긴 유리 컴포넌트
  1) 테두리 빛: 여러 각도에서 빛이 맺히고 9초에 한 바퀴 돎 (conic → SweepGradient)
  2) 표면 반사점: 빛 방향을 따라 하얀 반사광이 이동
  3) 두께감: 위 가장자리 밝은 선, 아래 가장자리 어두운 선
  + 피그마 값: 채우기(흰색 25%/50%를 배경에 합친 색), 바깥 그림자 Y4
  배경이 밝은 크림색이라, 어두운 부분은 하얀 대신 옅은 금색(#D08025)으로 대비를 줌
*/

const PAD = 16; // 그림자가 들어갈 여백
const DURATION = 9000; // 한 바퀴 시간(ms)
const START = (-3 * Math.PI) / 4; // 시작 빛 방향: 왼쪽 위 (피그마 -45°)

const GLASS = {
  back: { w: 50, h: 50, r: 25, fill: "#FFFBE7", blur: 4 },
  pill: { w: 204, h: 41, r: 20, fill: "#FFFBE7", blur: 4 },
  bar: { w: 342, h: 82, r: 20, fill: "#FFFBE7", blur: 4 },
  tab: { w: 79, h: 64, r: 16, fill: "#FFFDF3", blur: 2 },
  card: { w: 354, h: 340, r: 28, fill: "#FFFBE7", blur: 4 }, // ← 추가: 홈 실시간 카드
  row: { w: 354, h: 72, r: 18, fill: "#FFFBE7", blur: 4 }, // ← 추가: 홈 아래 메뉴 줄
};

const RIM_COLORS = [
  "rgba(255,255,255,1)",
  "rgba(255,255,255,0.35)",
  "rgba(208,128,37,0.18)",
  "rgba(255,255,255,0.85)",
  "rgba(208,128,37,0.15)",
  "rgba(255,255,255,0.95)",
  "rgba(208,128,37,0.2)",
  "rgba(255,255,255,0.5)",
  "rgba(255,255,255,1)",
];
const RIM_POS = [0, 35, 90, 150, 185, 215, 270, 320, 360].map((d) => d / 360);

type Props = {
  kind: keyof typeof GLASS;
  style?: StyleProp<ViewStyle>;
  children?: ReactNode;
  onPress?: () => void; // 넣으면 누를 때 살짝 작아짐
  width?: number; // 화면이 좁을 때 줄인 너비 (없으면 피그마 너비)
};

export default function Glass({ kind, style, children, onPress, width }: Props) {
  const { h, r, fill, blur } = GLASS[kind];
  const w = width ?? GLASS[kind].w;
  const x = PAD;
  const y = PAD;
  const cx = x + w / 2;
  const cy = y + h / 2;

  // 빛 각도: 계속 돎
  const angle = useSharedValue(START);
  useEffect(() => {
    angle.value = withRepeat(
      withTiming(START + Math.PI * 2, {
        duration: DURATION,
        easing: Easing.linear,
      }),
      -1,
      false,
    );
    return () => cancelAnimation(angle);
  }, []);

  const rimTransform = useDerivedValue(() => [{ rotate: angle.value }]);
  // 반사점: 빛이 오는 쪽 가장자리 근처
  const spot = useDerivedValue(() =>
    vec(
      cx + Math.cos(angle.value) * w * 0.4,
      cy + Math.sin(angle.value) * h * 0.55,
    ),
  );
  const spotBack = useDerivedValue(() =>
    vec(
      cx - Math.cos(angle.value) * w * 0.4,
      cy - Math.sin(angle.value) * h * 0.55,
    ),
  );

  const shape = rrect(rect(x, y, w, h), r, r);

  const body = (
    <View
      style={[
        { width: w, height: h, alignItems: "center", justifyContent: "center" },
        style,
      ]}
    >
      <Canvas
        pointerEvents="none"
        style={{
          position: "absolute",
          left: -PAD,
          top: -PAD,
          width: w + PAD * 2,
          height: h + PAD * 2,
        }}
      >
        {/* 본체 + 바깥 그림자 */}
        <RoundedRect x={x} y={y} width={w} height={h} r={r} color={fill}>
          <Shadow dx={0} dy={4} blur={blur} color="rgba(0,0,0,0.25)" />
        </RoundedRect>

        <Group clip={shape}>
          {/* 윗부분 광택 */}
          <RoundedRect x={x} y={y} width={w} height={h} r={r}>
            <LinearGradient
              start={vec(0, y)}
              end={vec(0, y + h)}
              colors={["rgba(255,255,255,0.45)", "rgba(255,255,255,0)"]}
              positions={[0, 0.55]}
            />
          </RoundedRect>

          {/* 표면 반사점 (빛 쪽은 크게, 반대쪽은 작게) */}
          <RoundedRect x={x} y={y} width={w} height={h} r={r}>
            <RadialGradient
              c={spot}
              r={Math.max(w, h) * 0.5}
              colors={[
                "rgba(255,255,255,0.6)",
                "rgba(255,255,255,0.12)",
                "rgba(255,255,255,0)",
              ]}
              positions={[0, 0.5, 1]}
            />
          </RoundedRect>
          <RoundedRect x={x} y={y} width={w} height={h} r={r}>
            <RadialGradient
              c={spotBack}
              r={Math.max(w, h) * 0.35}
              colors={["rgba(255,255,255,0.2)", "rgba(255,255,255,0)"]}
            />
          </RoundedRect>

          {/* 두께감: 위 밝은 선, 아래 어두운 선 */}
          <RoundedRect
            x={x}
            y={y}
            width={w}
            height={h}
            r={r}
            style="stroke"
            strokeWidth={2}
          >
            <LinearGradient
              start={vec(0, y)}
              end={vec(0, y + h)}
              colors={[
                "rgba(255,255,255,0.95)",
                "rgba(255,255,255,0)",
                "rgba(255,255,255,0)",
                "rgba(110,80,30,0.18)",
              ]}
              positions={[0, 0.15, 0.85, 1]}
            />
          </RoundedRect>
        </Group>

        {/* 테두리 빛: 돌아가는 빛 */}
        <RoundedRect
          x={x + 0.75}
          y={y + 0.75}
          width={w - 1.5}
          height={h - 1.5}
          r={r - 0.75}
          style="stroke"
          strokeWidth={1.5}
        >
          <SweepGradient
            c={vec(cx, cy)}
            colors={RIM_COLORS}
            positions={RIM_POS}
            origin={vec(cx, cy)}
            transform={rimTransform}
          />
        </RoundedRect>
      </Canvas>
      {children}
    </View>
  );

  if (!onPress) return body;
  return (
    <Pressable
      onPress={onPress}
      style={({ pressed }) => ({ transform: [{ scale: pressed ? 0.97 : 1 }] })}
    >
      {body}
    </Pressable>
  );
}

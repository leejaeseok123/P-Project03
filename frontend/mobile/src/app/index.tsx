import { Link } from "expo-router";
import { View, Text, Pressable, StyleSheet } from "react-native";

const MENUS = [
  {
    href: "/voice",
    title: "📞 통화 녹음 분석",
    desc: "녹음 파일을 올려서 보이스피싱 확인",
  },
  {
    href: "/sms",
    title: "💬 문자 분석",
    desc: "받은 문자를 붙여넣어 스미싱 확인",
  },
  {
    href: "/url",
    title: "🔗 URL 분석",
    desc: "의심 링크가 피싱 사이트인지 확인",
  },
] as const;

export default function Home() {
  return (
    <View style={styles.container}>
      <Text style={styles.heading}>무엇을 확인할까요?</Text>
      {MENUS.map((m) => (
        <Link key={m.href} href={m.href} asChild>
          <Pressable style={styles.card}>
            <Text style={styles.cardTitle}>{m.title}</Text>
            <Text style={styles.cardDesc}>{m.desc}</Text>
          </Pressable>
        </Link>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 20, gap: 14, backgroundColor: "#F5F7FA" },
  heading: { fontSize: 22, fontWeight: "700", marginBottom: 8 },
  card: { backgroundColor: "#fff", borderRadius: 16, padding: 20, gap: 6 },
  cardTitle: { fontSize: 18, fontWeight: "600" },
  cardDesc: { fontSize: 14, color: "#666" },
});

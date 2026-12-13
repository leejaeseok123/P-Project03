from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple, Union

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class WeightedRule:
    name: str
    pattern: re.Pattern
    weight: float


# 1. SMS Rule-Based Detector
class SmsRuleDetector:

    def __init__(self, threshold: float = 0.5) -> None:
        self.threshold = threshold
        self.rules: List[WeightedRule] = [
            # 1) Broken/lost phone, temporary phone + family/acquaintance impersonation
            WeightedRule(
                "broken_phone_temp_number",
                re.compile(r"(액정|폰\s*고장|임시폰|휴대폰\s*분실|다른\s*번호|번호\s*바뀌|친구\s*폰|통화\s*안\s*돼)"),
                0.55,
            ),
            WeightedRule(
                "family_acquaintance_title",
                re.compile(r"(엄마|아빠|어머니|아버지|언니|오빠|누나|형|선배님|후배|자기야|여보)"),
                0.20,
            ),
            # 2) Requests for financial info, verification codes, or money
            WeightedRule(
                "card_auth_proxy_request",
                re.compile(r"(카드\s*앞뒤|신분증\s*사진|기프트카드|문화상품권|인증번호.{0,12}(받아|보내|알려)|대신\s*결제|급하게\s*결제|통관비|송금)"),
                0.55,
            ),
            WeightedRule(
                "remote_control_app_install",
                re.compile(r"(원격\s*제어|팀뷰어|애니데스크|앱\s*설치|apk|보안\s*앱)"),
                0.70,
            ),
            # 3) Side hustle, investment, stock tip room, and safe-payment lures
            WeightedRule(
                "high_pay_part_time_job",
                re.compile(r"(일당\s*\d+만|건당\s*\d+천|당일\s*지급|재택.{0,12}(리뷰|알바|부업)|좋아요\s*누르기|서류\s*전달\s*알바)"),
                0.65,
            ),
            WeightedRule(
                "investment_tip_room_ipo",
                re.compile(r"(리딩방|추천\s*종목|무료\s*리딩|공모주\s*우선|수익률|코인.{0,12}벌|VIP팀)"),
                0.65,
            ),
            WeightedRule(
                "secondhand_safe_payment_link",
                re.compile(r"(안전\s*결제|안전\s*거래|판매\s*승인|결제\s*확인).{0,25}(링크|http|www|\.kr|\.com)"),
                0.65,
            ),
            # 4) Delivery/refund/customer service + external action lures
            WeightedRule(
                "delivery_refund_bait",
                re.compile(r"(주소.{0,10}(잘못|수정)|반송|환급\s*대상|신청서\s*작성|주문하신\s*거\s*아니시면)"),
                0.50,
            ),
            WeightedRule(
                "external_channel_link_lure",
                re.compile(r"(https?://\S+|www\.\S+|\[링크\]|오픈\s*채팅|카톡\s*(추가|주세요|으로)|상담원\s*연결)"),
                0.35,
            ),
            # 5) Romance scam / unsolicited stranger contact
            WeightedRule(
                "stranger_approach_impersonation",
                re.compile(r"(번호\s*잘못\s*저장|저\s*기억하세요|해외\s*파견)"),
                0.50,
            ),
        ]

        # Whitelist patterns
        self.benign_rules: List[WeightedRule] = [
            WeightedRule(
                "normal_verification_notice",
                re.compile(r"인증번호.{0,15}(입력해주세요|입니다|타인에게\s*절대)"),
                -0.45,
            ),
            WeightedRule(
                "normal_financial_transaction_alert",
                re.compile(r"\[Web발신\].{0,40}(입금|출금|승인|잔액|누적|청구되었습니다|도착\s*예정)"),
                -0.40,
            ),
        ]

    def explain(self, text: str) -> Dict[str, object]:
        text = "" if text is None else str(text)
        score = 0.0
        matched: List[str] = []

        for rule in self.rules:
            if rule.pattern.search(text):
                score += rule.weight
                matched.append(f"+{rule.name}({rule.weight:.2f})")

        for rule in self.benign_rules:
            if rule.pattern.search(text):
                score += rule.weight
                matched.append(f"{rule.name}({rule.weight:.2f})")

        prob = float(np.clip(score, 0.0, 1.0))
        return {
            "score": prob,
            "pred": int(prob >= self.threshold),
            "matched_rules": matched,
        }

    def predict_proba(self, texts: Sequence[str]) -> np.ndarray:
        probs = np.array([self.explain(t)["score"] for t in texts], dtype=float)
        return np.column_stack([1.0 - probs, probs])

    def predict(self, texts: Sequence[str]) -> np.ndarray:
        return (self.predict_proba(texts)[:, 1] >= self.threshold).astype(int)


# 2. URL Rule-Based Detector
class UrlRuleDetector:

    def __init__(self, threshold: float = 0.40) -> None:
        self.threshold = threshold

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        scores = np.zeros(len(df), dtype=float)

        scores += np.where(df["IsDomainIP"] == 1, 0.55, 0.0)

        scores += np.where((df["SchemeKnown"] == 1) & (df["IsHTTPS"] == 0), 0.25, 0.0)

        scores += np.where(df["URLLength"] >= 75, 0.20, 0.0)
        scores += np.where(df["DomainLength"] >= 25, 0.25, 0.0)

        scores += np.where(df["NoOfSubDomain"] >= 2, 0.25, 0.0)
        scores += np.where(df["NoOfDots"] >= 3, 0.15, 0.0)

        scores += np.where(df["DigitRatioInURL"] >= 0.10, 0.20, 0.0)
        scores += np.where(
            (df["NoOfQMark"] >= 1) & ((df["NoOfEquals"] >= 2) | (df["NoOfAmpersand"] >= 1)),
            0.15,
            0.0,
        )

        scores += np.where(df["TLDLength"] >= 5, 0.10, 0.0)

        probs = np.clip(scores, 0.0, 1.0)
        return np.column_stack([1.0 - probs, probs])

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return (self.predict_proba(df)[:, 1] >= self.threshold).astype(int)


# 3. Voice Rule-Based Detector
class VoiceRuleDetector:

    def __init__(self, threshold: float = 0.50) -> None:
        self.threshold = threshold
        self.rules: List[WeightedRule] = [
            WeightedRule(
                "law_enforcement_finance_impersonation",
                re.compile(r"(서울중앙지검|지검|검찰청|수사관|사무관|경찰서|지능범죄|금융감독원|금감원|법원\s*등기)"),
                0.35,
            ),
            WeightedRule(
                "mule_account_identity_theft",
                re.compile(r"(대포\s*통장|명의\s*도용|불법\s*통장|통장.{0,12}(개설|판매|양도)|스텔스\s*계좌|피해자\s*입증)"),
                0.35,
            ),
            WeightedRule(
                "case_summons_pressure",
                re.compile(r"(사건\s*번호|소환장|고소장|참고인\s*조사|출석\s*요구|공문|벌금|처벌|구속)"),
                0.25,
            ),
            WeightedRule(
                "recording_isolation_inducement",
                re.compile(r"(약식\s*녹취|녹취\s*조사|녹취\s*진행|조용한\s*(데|공간)|혼자\s*계시|다른\s*사람.{0,10}들으면|잡음)"),
                0.25,
            ),
            WeightedRule(
                "asset_check_safe_account",
                re.compile(r"(예금자\s*보호|안전\s*계좌|보호.{0,10}자산|사용\s*중지|사용\s*정지|계좌.{0,10}몇\s*개|잔액|입출금|적금|청약)"),
                0.25,
            ),
            WeightedRule(
                "fake_site_remote_access_lure",
                re.compile(r"(주소창|킥스|kics|나의\s*사건\s*조회|실명\s*인증|인터넷으로\s*조회|팀뷰어|원격)"),
                0.35,
            ),
        ]

    def explain(self, text: str) -> Dict[str, object]:
        text = "" if text is None else str(text)
        score = 0.0
        matched: List[str] = []
        for rule in self.rules:
            if rule.pattern.search(text):
                score += rule.weight
                matched.append(rule.name)
        prob = float(np.clip(score, 0.0, 1.0))
        return {
            "score": prob,
            "pred": int(prob >= self.threshold),
            "matched_rules": matched,
        }

    def predict_proba(self, texts: Sequence[str]) -> np.ndarray:
        probs = np.array([self.explain(t)["score"] for t in texts], dtype=float)
        return np.column_stack([1.0 - probs, probs])

    def predict(self, texts: Sequence[str]) -> np.ndarray:
        return (self.predict_proba(texts)[:, 1] >= self.threshold).astype(int)
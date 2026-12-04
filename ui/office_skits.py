"""Authored office beats, expanded into compact, reusable choreography."""

from dataclasses import dataclass, replace
from functools import cache


@dataclass(frozen=True, slots=True)
class Step:
    seconds: float
    motion: str
    move: str
    prop: str
    effect: str
    speed: float = 1.0
    speak: bool = False


@dataclass(frozen=True, slots=True)
class Skit:
    skit_id: str
    title: str
    category: str
    character: str | None
    steps: tuple[Step, ...]
    speech: tuple[str, str, str]
    partner_steps: tuple[Step, ...] = ()
    partner_speech: tuple[str, str, str] = ()
    zone: str = "floor"
    receiver: str | None = None

    def line(self, character, partner=False):
        lines = self.partner_speech if partner else self.speech
        return lines[CHARACTERS.index(character)]


CHARACTERS = ("gemhwang", "claude", "chatjip")
# Each profile has a setup, a payoff and a response. The USB and paper gags
# add a fourth beat for the final connection and the cleanup respectively.
PROFILES = {
    "bench": ((.9, "working", "move_to_zone", "glint", .85), (2.15, "working", "hold", "spark", 1.55),
              (1.35, "idle", "wobble_trip", "glint", 1)),
    "inspect": ((1.15, "carry", "move_to_zone", "trail", 1), (2.4, "research", "hold", "glint", .85),
                (1.35, "research", "wobble_trip", "spark", 1)),
    "hunt": ((.8, "alert", "hold", "sweat", 1), (2.7, "carry", "chase_target", "trail", 1.25),
             (1.25, "done", "hop_arc", "spark", 1)),
    "panic": ((.85, "alert", "wobble_trip", "sweat", 1.2), (2.4, "carry", "move_to_zone", "trail", 1.15),
              (1.25, "alert", "hold", "puff", .85)),
    "cheer": ((1.05, "carry", "move_to_zone", "glint", 1), (1.65, "done", "hop_arc", "confetti", 1.25),
              (1.65, "done", "spin_flip", "spark", 1)),
    "break": ((1.3, "idle", "patrol_lr", "trail", .85), (2.4, "idle", "hold", "puff", .75),
              (1.45, "idle", "wobble_trip", "glint", .8)),
    "rush": ((1.05, "working", "hold", "glint", 1), (2.15, "working", "wobble_trip", "spark", 2),
             (1.3, "idle", "hold", "puff", .8)),
    "sweep": ((1.2, "carry", "patrol_lr", "trail", 1), (2.5, "working", "patrol_lr", "spark", 1.2),
              (1.2, "idle", "hold", "glint", 1)),
    "trip": ((1.0, "carry", "patrol_lr", "trail", 1), (1.5, "alert", "wobble_trip", "papers", 1.25),
             (1.25, "research", "move_to_zone", "papers", .85), (1.25, "carry", "hold", "glint", 1)),
    "usb": ((.95, "working", "hold", "sweat", 1), (.95, "research", "spin_flip", "sweat", 1),
            (1.25, "working", "hold", "spark", 1.2), (1.15, "done", "hop_arc", "glint", 1)),
    "nap": ((1.2, "carry", "move_to_zone", "trail", .8), (3.7, "sleep", "hold", "puff", .65),
            (1.15, "idle", "hold", "glint", .8)),
}


def voices(stem):
    return (f"{stem}어~!", f"{stem}습니다.", f"{stem}어.")


def solo_step(beat, prop, speak):
    seconds, motion, move, effect, speed = beat
    if prop == "fire_extinguisher":
        effect = "foam"
    elif prop == "laptop_fire":
        effect = "puff"
    elif prop == "lgtm_stamp" and motion == "done":
        effect = "stamp"
    return Step(seconds, motion, move, prop, effect, speed, speak)


def read_solos(source, character=None):
    for row in source.strip().splitlines():
        skit_id, title, category, profile, prop, zone, line = row.split("|")
        props = prop.split(",")
        beats = PROFILES[profile]
        speech_at = 2 if profile in {"usb", "trip"} else 1
        steps = tuple(solo_step(beat, props[min(index, len(props) - 1)], index == speech_at)
                      for index, beat in enumerate(beats))
        speech = voices(line) if character is None else tuple(
            line if key == character else "" for key in CHARACTERS)
        yield Skit(f"{character}.{skit_id}" if character else skit_id,
                   title, category, character, steps, speech, zone=zone)


SHARED = """
duck_debug|오리한테 코드 설명|coding|bench|rubber_duck|desk|오리가 원인을 잡았
duck_silence|오리의 침묵 리뷰|research|inspect|rubber_duck,sticky_notes|desk|오리도 답을 아꼈
duck_standup|고무 오리 스탠드업|collab|break|rubber_duck,megaphone|floor|오리 차례까지 챙겼
hotfix_foam|핫픽스 소화 훈련|alert|panic|laptop_fire,fire_extinguisher,bsod_mini|floor|불 끄고 저장했
laptop_smoke|노트북 연기 실험|alert|panic|laptop_fire,mini_fan|desk|연기만 먼저 배포됐
paper_cleanup|서류 대소동|idle|trip|paper_burst,paper_burst,paper_burst,parcel_box|inbox|종이 다 주웠
paper_audit|날아간 회의록|research|hunt|paper_burst,paper_plane,sticky_notes|inbox|회의록이 먼저 퇴근했
bug_net|초록 버그 포획|coding|hunt|flying_bug,bug_net,bug_net|floor|버그 한 마리 잡았
bug_specimen|버그 표본 조사|research|inspect|bug_net,magnifying_clue,flying_bug|plant|더듬이까지 확인했
usb_flip|USB 세 번의 진실|terminal|usb|usb_plug|desk|세 번째에 꽂았
blue_screen|블루스크린 1면|alert|panic|bsod_mini,megaphone,apology_sweat|desk|파란 화면 확인했
coffee_overclock|커피 링거 오버클럭|coding|rush|coffee_iv,espresso_shot,mini_fan|coffee|타자 속도 두 배 됐
espresso_bench|에스프레소 벤치마크|terminal|rush|espresso_shot,bsod_mini,mini_fan|coffee|카페인이 먼저 돌았
noodle_timer|컵라면 3분 흉내|idle|break|cup_noodle,hourglass_wait,cup_noodle|coffee|뚜껑을 살짝 열었
noodle_ci|면 익는 동안 CI|terminal|inspect|cup_noodle,hourglass_wait,bsod_mini|coffee|면이 먼저 익었
loose_bolt|서버의 느슨한 나사|terminal|inspect|server_rack,gear_wrench,server_rack|wall|볼트 한 칸 조였
server_chorus|서버 LED 합창|terminal|rush|server_rack,music_notes,server_rack|wall|초록불 셋 켰
refactor_sweep|리팩터링 봄맞이|coding|sweep|broom_sweep|floor|죽은 코드를 쓸었
dust_review|먼지 속의 TODO|research|inspect|broom_sweep,magnifying_clue,sticky_notes|floor|먼지 밑 TODO 찾았
sticky_wall|포스트잇 폭포|research|inspect|sticky_notes,whiteboard_chart,sticky_notes|wall|메모가 벽을 덮었
sticky_sort|포스트잇 색깔 정렬|coding|bench|whiteboard_chart,sticky_notes,git_branch|desk|급한 것만 노랗게 골랐
deploy_call|배포 방송|done|cheer|megaphone,trophy_confetti,server_rack|floor|배포 끝을 알렸
deploy_abort|배포 멈춤 안내|alert|panic|megaphone,server_rack,apology_sweat|wall|배포 버튼에서 손 뗐
gold_cup|테스트 우승컵|done|cheer|trophy_confetti,medal_ribbon,trophy_confetti|floor|테스트 컵 들었
low_battery|1% 경보|alert|panic|battery_low,usb_plug,battery_low|desk|1퍼에서 살았
idea_booster|아이디어 점화|coding|cheer|whiteboard_chart,argon_rocket,sticky_notes|floor|아이디어부터 발사했
sorry_board|조용한 사과판|alert|inspect|bsod_mini,apology_sweat|inbox|사과판 세웠
bug_rain|버그 소나기|alert|panic|flying_bug,umbrella_rain,broom_sweep|floor|버그 비 피했
diagram_spaghetti|스파게티 아키텍처|research|inspect|git_branch,whiteboard_chart,sticky_notes|wall|선 두 가닥 풀었
diagram_exit|아키텍처 비상구|research|inspect|whiteboard_chart,megaphone,git_branch|wall|우회로 하나 그렸
parcel_deps|의존성 택배|terminal|inspect|parcel_box,gear_wrench,sticky_notes|inbox|상자에서 상자 나왔
parcel_empty|빈 패키지 배송|terminal|trip|parcel_box,paper_burst,magnifying_clue,parcel_box|inbox|빈 상자만 받았
cool_head|머리 식히기|idle|break|mini_fan,apology_sweat,espresso_shot|coffee|머리 열 식혔
fan_server|서버에 선풍기 양보|alert|rush|laptop_fire,mini_fan,server_rack|wall|팬을 서버에 돌렸
glasses_wipe|리뷰 전 렌즈 닦기|research|inspect|glasses_polish,magnifying_clue,whiteboard_chart|desk|렌즈부터 닦았
donut_mystery|도넛 실종 사건|idle|hunt|donut_snack,magnifying_clue,donut_snack|coffee|도넛 한 입 남겼
fish_filling|붕어빵 단면 조사|research|inspect|bungeoppang,magnifying_clue,bungeoppang|coffee|팥 분포 확인했
cat_cursor|고양이 발과 커서|coding|hunt|cat_paw,usb_plug,cat_paw|desk|발자국만 남았
bee_patrol|황금 꿀벌 추적|idle|hunt|bee_friend,bee_friend,donut_snack|plant|벌이랑 인사했
bee_desk|꿀벌 책상 검사|research|inspect|bee_friend,sticky_notes,bee_friend|desk|벌부터 출석했
clue_logs|로그 발자국|research|inspect|magnifying_clue,bsod_mini,sticky_notes|wall|마지막 줄 찾았
ci_wait|CI 모래시계|terminal|inspect|hourglass_wait,server_rack,hourglass_wait|wall|CI는 더 기다렸
hourglass_flip|모래시계 뒤집기|idle|break|hourglass_wait|desk|시간을 뒤집었
merge_sparks|병합 나무 불꽃|coding|bench|git_branch,gear_wrench,git_branch|desk|가지 둘 붙였
branch_prune|브랜치 가지치기|terminal|rush|git_branch,broom_sweep,sticky_notes|wall|묵은 가지 쳐냈
medal_polish|메달 닦는 날|done|inspect|glasses_polish,medal_ribbon,trophy_confetti|floor|메달에 광 냈
music_compile|컴파일 콧노래|coding|rush|music_notes,server_rack,music_notes|desk|컴파일 박자 맞췄
music_solo|키보드 독주회|terminal|rush|usb_plug,music_notes,megaphone|floor|마지막 음 눌렀
stretch_wrist|손목 펴기|idle|break|stretch_yoga|floor|손목 좀 폈
stretch_reboot|어깨 재부팅|idle|cheer|stretch_yoga,gear_wrench,stretch_yoga|floor|어깨 재부팅했
plant_umbrella|화분에 우산|idle|inspect|umbrella_rain,bee_friend,umbrella_rain|plant|화분에 그늘 폈
charging_nap|충전 중 눈붙이기|idle|nap|battery_low,hourglass_wait,battery_low|floor|충전하며 눈 붙였
quiet_desk|오리 지키는 낮잠|idle|nap|rubber_duck,music_notes,rubber_duck|desk|오리한테 자리 맡겼
lgtm_slam|LGTM 도장 쾅|done|cheer|paper_burst,lgtm_stamp,lgtm_stamp|inbox|승인 도장 찍었
lgtm_ink|도장 잉크 보충|done|inspect|lgtm_stamp,espresso_shot,lgtm_stamp|desk|도장 잉크 채웠
printer_jam|프린터 걸림 해제|alert|trip|parcel_box,paper_burst,gear_wrench,paper_burst|inbox|끼인 종이 뺐
smoke_bells|연기 속 배포 벨|alert|panic|laptop_fire,megaphone,fire_extinguisher|floor|연기부터 알렸
alert_test|사이렌 연습|alert|rush|megaphone,music_notes,apology_sweat|floor|사이렌 시험 끝냈
refund_package|패키지 반송|terminal|trip|parcel_box,paper_burst,lgtm_stamp,parcel_box|inbox|반송 도장 찍었
net_cleanup|포획망 손질|coding|inspect|bug_net,gear_wrench,bug_net|inbox|찢어진 망 기웠
cookie_cache|캐시 간식 정리|coding|bench|donut_snack,broom_sweep,parcel_box|coffee|간식 캐시를 비웠
rollback_glass|렌즈로 롤백 확인|research|inspect|git_branch,glasses_polish,git_branch|desk|롤백 지점 다시 봤
umbrella_build|비 오는 빌드|terminal|inspect|umbrella_rain,server_rack,hourglass_wait|wall|빌드 떠내려갈 뻔했
plant_parcel|화분 앞 오배송|idle|inspect|parcel_box,bee_friend,sticky_notes|plant|주소 다시 읽었
tiny_fanfare|작은 나팔 축하|done|cheer|music_notes,megaphone,medal_ribbon|floor|완료 팡파르 불었
release_rocket|릴리스 발사|done|cheer|server_rack,argon_rocket,trophy_confetti|floor|릴리스 점화했
release_noodle|릴리스 라면식|done|cheer|cup_noodle,medal_ribbon,espresso_shot|coffee|릴리스에 라면 올렸
panic_plugin|플러그인 플러그|alert|usb|battery_low,usb_plug,server_rack,battery_low|wall|전원부터 다시 꽂았
cleanup_badge|청소 당번 훈장|done|cheer|broom_sweep,medal_ribbon,medal_ribbon|floor|청소 훈장 받았
five_papers|종이 다섯 장 구조|coding|trip|sticky_notes,paper_burst,paper_burst,lgtm_stamp|inbox|다섯 장 다 건졌
debug_sip|한 모금 디버그|coding|bench|rubber_duck,espresso_shot,rubber_duck|desk|한 모금에 풀렸
wrench_misfit|안 맞는 스패너|terminal|usb|gear_wrench,gear_wrench,usb_plug,gear_wrench|wall|맞는 공구 찾았
footprint_sweep|발자국 지우기|research|hunt|magnifying_clue,broom_sweep,cat_paw|floor|발자국 하나 남겼
review_break|리뷰 중 붕어빵|idle|break|whiteboard_chart,bungeoppang,glasses_polish|coffee|팥 한 입 먹었
cold_coffee|얼음 된 커피|idle|break|espresso_shot,mini_fan,hourglass_wait|coffee|커피가 먼저 식었
golden_usb|USB 연결 기념일|done|usb|usb_plug,usb_plug,usb_plug,medal_ribbon|desk|한 번에 꽂은 줄 알았
last_test|마지막 테스트의 반전|alert|panic|trophy_confetti,bsod_mini,hourglass_wait|desk|마지막 한 줄이 터졌
staging_confetti|스테이징 리허설|done|cheer|paper_plane,trophy_confetti,sticky_notes|floor|축하도 예행연습했
"""


# Partners share a clock. Each row gives the initiating prop, exchange,
# receipt, and the two sides of the joke.
PAIRS = """
paper_plane|종이비행기 PR|paper_burst,paper_plane,lgtm_stamp|paper_burst,lgtm_stamp,lgtm_stamp|PR을 날렸|받아서 승인했
coffee_delivery|커피 긴급 배송|espresso_shot,espresso_shot,mini_fan|battery_low,espresso_shot,coffee_iv|커피 배달 왔|한 모금 받고 깼
high_five|완료 하이파이브|medal_ribbon,high_five,trophy_confetti|trophy_confetti,high_five,medal_ribbon|손바닥 맞췄|축하 확인했
rps|가위바위보 당번|rps_hand,rps_hand,medal_ribbon|rps_hand,rps_hand,broom_sweep|가위 내서 이겼|청소 당번 됐
battery_rescue|클로드짱 충전 구조|usb_plug,usb_plug,espresso_shot|battery_low,battery_low,battery_low|충전선 건넸|1퍼에서 살아났|claude
bug_pincer|버그 양쪽 포위|flying_bug,bug_net,bug_net|magnifying_clue,flying_bug,bug_net|왼쪽 빈틈 막았|초록 버그 잡았
cup_phone|종이컵 수신 시험|paper_cup_phone,paper_cup_phone,music_notes|paper_cup_phone,paper_cup_phone,apology_sweat|한 줄 전송했|종이컵으로 받았
duck_handoff|오리 리뷰 인수인계|rubber_duck,rubber_duck,sticky_notes|whiteboard_chart,rubber_duck,lgtm_stamp|오리한테 넘겼|오리 의견 적었
donut_split|도넛 반반 회의|donut_snack,donut_snack,sticky_notes|magnifying_clue,donut_snack,espresso_shot|반으로 나눴|큰 쪽 확인했
umbrella_share|둘이 쓰는 우산|flying_bug,umbrella_rain,umbrella_rain|apology_sweat,umbrella_rain,bee_friend|우산 같이 폈|어깨만 젖었
wrench_relay|렌치 릴레이|server_rack,gear_wrench,high_five|magnifying_clue,gear_wrench,server_rack|렌치 건넸|마지막 나사 조였
nap_cover|낮잠 교대|hourglass_wait,sticky_notes,battery_low|coffee_iv,hourglass_wait,rubber_duck|잠깐 눈 붙였|자리 대신 지켰
noodle_trade|라면과 붕어빵 교환|cup_noodle,cup_noodle,bungeoppang|bungeoppang,bungeoppang,cup_noodle|면 한 젓가락 줬|팥 한 입 돌려줬
chart_review|화이트보드 합동 검토|whiteboard_chart,git_branch,sticky_notes|glasses_polish,whiteboard_chart,lgtm_stamp|선 하나 더 그렸|교차점 확인했
sweep_team|합동 리팩터링|broom_sweep,broom_sweep,medal_ribbon|cat_paw,broom_sweep,parcel_box|왼쪽부터 쓸었|오른쪽 먼지 담았
deploy_duet|배포 이중창|megaphone,music_notes,trophy_confetti|server_rack,music_notes,medal_ribbon|배포 박자 넣었|마지막 음 받았
fire_drill|소화기 이어달리기|laptop_fire,fire_extinguisher,high_five|megaphone,mini_fan,apology_sweat|모의 화재 껐|잔연기 확인했
bee_post|꿀벌 우편 배달|bee_friend,paper_plane,bee_friend|paper_burst,parcel_box,sticky_notes|벌 편지 보냈|받는 사람 적었
box_double|상자 속 상자|parcel_box,parcel_box,gear_wrench|magnifying_clue,parcel_box,apology_sweat|겉상자 열었|안에도 상자 있었
ci_finish|CI 결승선|hourglass_wait,server_rack,high_five|rubber_duck,lgtm_stamp,trophy_confetti|초록불 들어왔|도장으로 확인했
"""


def read_pairs():
    for row in PAIRS.strip().splitlines():
        skit_id, title, outgoing, incoming, line, reply, *receiver = row.split("|")
        effects = {
            "paper_plane": ("glint", "flight", "stamp"),
            "coffee_delivery": ("puff", "glint", "puff"),
            "high_five": ("glint", "contact", "confetti"),
            "bug_pincer": ("trail", "trail", "spark"),
            "fire_drill": ("sweat", "foam", "glint"),
            "bee_post": ("trail", "flight", "glint"),
            "cup_phone": ("glint", "string", "glint"),
        }.get(skit_id, ("trail", "glint", "spark"))
        phase_times = (1.65, 1.85, 1.7)
        send_moves = ("approach_partner", "chase_target" if skit_id == "bug_pincer" else "hold", "hold")
        take_moves = ("approach_partner", "chase_target" if skit_id == "bug_pincer" else "hold", "hold")
        # The receiver raises the stamp in the catch, then slams it during the reply.
        take_effects = ("trail", "glint", "stamp" if skit_id == "paper_plane" else "confetti")
        send_final = "glint" if skit_id == "paper_plane" else effects[2]
        yield Skit(
            skit_id, title, "collab", None,
            tuple(Step(seconds, motion, move, prop, effect, 1, index == 1)
                  for index, (seconds, motion, move, prop, effect) in enumerate(zip(
                      phase_times, ("carry", "working", "done"), send_moves, outgoing.split(","),
                      (*effects[:2], send_final)))),
            voices(line),
            tuple(Step(seconds, motion, move, prop, effect, 1, index == 2)
                  for index, (seconds, motion, move, prop, effect) in enumerate(zip(
                      phase_times, ("carry", "research", "done"), take_moves, incoming.split(","), take_effects))),
            voices(reply),
            receiver=receiver[0] if receiver else None,
        )


SIGNATURES = {
    "gemhwang": """
rocket_napkin|냅킨 설계 로켓|coding|cheer|sticky_notes,argon_rocket,whiteboard_chart|floor|냅킨 설계 발사다~!
rocket_launchpad|책상 발사대|coding|bench|gear_wrench,argon_rocket,server_rack|desk|발사대 내 자리야!
rocket_umbrella|우산 로켓 개조|research|inspect|umbrella_rain,argon_rocket,whiteboard_chart|wall|우산도 날 수 있어!
rocket_crosswind|로켓 옆바람 시험|terminal|rush|mini_fan,argon_rocket,server_rack|floor|바람 역방향 간다!
rocket_return|궤도 귀환|done|cheer|argon_rocket,trophy_confetti,parcel_box|floor|착륙까지 됐어!
rocket_sparkler|작은 로켓 불꽃|idle|cheer|argon_rocket,music_notes,argon_rocket|floor|불꽃 작게도 돼!
rocket_abort|카운트다운 중단|alert|panic|argon_rocket,fire_extinguisher,apology_sweat|wall|삼, 이, 잠깐!
bee_race|꿀벌 경주 도전|idle|hunt|bee_friend,bee_friend,medal_ribbon|plant|벌이랑 한 바퀴!
bee_pitch|꿀벌 투자 설명회|research|inspect|whiteboard_chart,bee_friend,sticky_notes|plant|꿀은 수익이야!
bee_mail|꿀벌 우체국|coding|hunt|paper_plane,bee_friend,parcel_box|inbox|벌 우편 왔어!
duck_rocket|오리 탑승 심사|research|inspect|rubber_duck,argon_rocket,glasses_polish|desk|오리도 타고 싶대!
duck_fanfare|오리 환호단|done|cheer|rubber_duck,megaphone,trophy_confetti|floor|꽥꽥, 성공이야!
foam_blast|거품 눈보라|alert|panic|laptop_fire,fire_extinguisher,umbrella_rain|floor|거품이 눈 같아!
noodle_fuel|라면 연료 시험|terminal|rush|cup_noodle,argon_rocket,gear_wrench|coffee|국물로 갈까?
red_button|커다란 버튼 호기심|alert|usb|usb_plug,server_rack,bsod_mini,fire_extinguisher|wall|내가 만졌어!
fast_branch|브랜치 지름길|coding|rush|git_branch,argon_rocket,broom_sweep|desk|이 가지로 뛰자!
sticky_tower|포스트잇 탑 쌓기|coding|bench|sticky_notes,whiteboard_chart,trophy_confetti|desk|한 장 더 올라가!
mini_parade|혼자서 하는 퍼레이드|done|cheer|megaphone,medal_ribbon,music_notes|floor|나 혼자 행진!
donut_orbit|도넛 궤도|idle|break|argon_rocket,donut_snack,bee_friend|coffee|딱 한 입만 먹었어!
cat_launch|고양이 발사 버튼|coding|hunt|cat_paw,argon_rocket,cat_paw|floor|발로 눌렀잖아!
fan_glider|선풍기 활공|idle|break|mini_fan,paper_plane,mini_fan|floor|바람 타고 간다!
stamp_firework|폭죽 도장|done|cheer|lgtm_stamp,trophy_confetti,lgtm_stamp|inbox|도장도 축포야!
bean_booster|팥 부스터|idle|break|bungeoppang,argon_rocket,bungeoppang|coffee|팥 연료 추가!
rubber_alarm|오리 비상벨|alert|rush|rubber_duck,megaphone,laptop_fire|floor|오리가 울렸어!
wrench_antenna|렌치 안테나|terminal|inspect|gear_wrench,paper_cup_phone,server_rack|wall|우주 응답 왔어!
""",
    "claude": """
battery_last|마지막 1퍼센트|alert|panic|battery_low,usb_plug,battery_low|desk|아직 1퍼센트입니다.
battery_contract|충전 조건 협상|terminal|inspect|sticky_notes,battery_low,usb_plug|wall|충전 조건을 확인했습니다.
battery_meter|잔량계 교정|research|inspect|battery_low,magnifying_clue,whiteboard_chart|desk|표시와 실측이 다릅니다.
battery_log|다섯 시간의 기록|terminal|rush|battery_low,server_rack,hourglass_wait|wall|다섯 시간은 버텼습니다.
battery_save|충전 직전 저장|done|cheer|battery_low,usb_plug,medal_ribbon|desk|저장을 먼저 마쳤습니다.
battery_pause|배터리와 점심 휴식|idle|nap|battery_low,hourglass_wait,espresso_shot|floor|저도 충전하겠습니다.
battery_ledger|배터리 장부|coding|bench|battery_low,sticky_notes,server_rack|desk|충전 주기를 기록했습니다.
battery_smoke|충전기 발열 점검|alert|panic|battery_low,mini_fan,fire_extinguisher|wall|열부터 식히겠습니다.
glasses_policy|렌즈 검수 규정|research|inspect|glasses_polish,whiteboard_chart,sticky_notes|desk|흠집은 없습니다.
duck_second_opinion|오리 자문 위원|coding|bench|rubber_duck,whiteboard_chart,lgtm_stamp|desk|오리의 의견을 받았습니다.
duck_minutes|오리 발언록|research|inspect|rubber_duck,sticky_notes,lgtm_stamp|inbox|꽥이라고 기록했습니다.
stamp_matrix|도장 판정표|done|cheer|whiteboard_chart,lgtm_stamp,medal_ribbon|inbox|승인 칸을 채웠습니다.
stamp_dry|도장 말리기|idle|break|lgtm_stamp,mini_fan,hourglass_wait|desk|잉크가 마를 때까지입니다.
tea_timer|정확한 티타임|idle|break|hourglass_wait,espresso_shot,hourglass_wait|coffee|추출 시간이 됐습니다.
branch_appendix|브랜치 부록|coding|bench|git_branch,sticky_notes,glasses_polish|desk|부록에 근거를 달았습니다.
quiet_siren|정중한 경보|alert|rush|megaphone,apology_sweat,bsod_mini|floor|잠시 주목해 주시겠어요?
parcel_receipt|택배 수령증|terminal|inspect|parcel_box,lgtm_stamp,sticky_notes|inbox|수령증을 동봉했습니다.
noodle_appendix|라면 조리 부록|research|inspect|cup_noodle,whiteboard_chart,hourglass_wait|coffee|건더기는 별도입니다.
bolt_torque|조임 토크 검수|terminal|inspect|gear_wrench,server_rack,gear_wrench|wall|규정 토크에 도달했습니다.
paper_numbering|종이 번호 복구|coding|trip|paper_burst,paper_burst,paper_burst,sticky_notes|inbox|순서대로 다시 뒀습니다.
bee_clearance|벌의 비행 허가|idle|hunt|bee_friend,lgtm_stamp,bee_friend|plant|화분까지 허가합니다.
stretch_minutes|휴식 의사록|idle|break|stretch_yoga,sticky_notes,stretch_yoga|floor|손목 휴식을 기록했습니다.
permit_medal|절차 완수 훈장|done|cheer|lgtm_stamp,medal_ribbon,trophy_confetti|floor|누락 항목은 없습니다.
blue_evidence|오류 화면 증거 보존|alert|inspect|bsod_mini,magnifying_clue,sticky_notes|desk|화면을 먼저 보관했습니다.
release_signature|릴리스 서명란|done|cheer|sticky_notes,lgtm_stamp,git_branch|inbox|마지막 서명을 마쳤습니다.
""",
    "chatjip": """
sorry_checksum|사과문 체크섬|alert|inspect|bsod_mini,apology_sweat,sticky_notes|desk|사과 문구 확인했어.
sorry_typo|사과판 오타 수정|alert|rush|apology_sweat,whiteboard_chart,lgtm_stamp|desk|사과판 오타 수정했어.
sorry_paper|사과문 낙하 보고|idle|trip|apology_sweat,paper_burst,paper_burst,parcel_box|inbox|사과문 회수했어.
sorry_hotfix|핫픽스 후 사과|alert|panic|laptop_fire,fire_extinguisher,apology_sweat|floor|불 껐어. 내 실수야.
sorry_late|늦어진 빌드 안내|terminal|inspect|hourglass_wait,apology_sweat,server_rack|wall|빌드 지연 확인했어.
sorry_usb|USB 방향 정정|terminal|usb|usb_plug,usb_plug,usb_plug,apology_sweat|desk|앞뒤 정정했어.
sorry_duck|오리에게 정정보고|coding|bench|rubber_duck,apology_sweat,sticky_notes|desk|오리한테도 정정했어.
sorry_banner|배포 후 정정 안내|done|cheer|megaphone,apology_sweat,lgtm_stamp|floor|정정 배포 끝냈어.
clue_order|로그 순서 대조|research|inspect|magnifying_clue,whiteboard_chart,sticky_notes|wall|순서 역전 확인했어.
clue_coffee|커피 농도 실측|research|inspect|espresso_shot,magnifying_clue,hourglass_wait|coffee|농도 정상 범위야.
clue_open_box|택배 내용물 대조|research|inspect|parcel_box,magnifying_clue,sticky_notes|inbox|내용물 하나 부족해.
clue_stray_bee|벌 위치 관측|idle|hunt|bee_friend,magnifying_clue,bee_friend|plant|벌 이동 방향 봤어.
git_revert|되돌린 병합|coding|bench|git_branch,gear_wrench,git_branch|desk|병합 전으로 돌렸어.
git_branch_count|가지 수 보고|terminal|rush|git_branch,server_rack,sticky_notes|wall|가지 수는 셋이야.
medal_silent|조용한 수상 보고|done|cheer|medal_ribbon,trophy_confetti,medal_ribbon|floor|훈장 하나 받았어.
stamp_one|도장 한 번이면 충분|done|cheer|paper_burst,lgtm_stamp,sticky_notes|inbox|도장 한 번 찍었어.
noodle_baseline|라면 기준 시간|idle|break|cup_noodle,hourglass_wait,cup_noodle|coffee|기준은 3분이야.
fan_diag|팬 소음 확인|terminal|inspect|mini_fan,server_rack,music_notes|wall|팬 소음 범위 안이야.
spare_plug|예비 충전선 점검|coding|inspect|usb_plug,battery_low,parcel_box|desk|예비 선 하나 있어.
paper_inventory|낙하 서류 재고|coding|trip|paper_burst,paper_burst,paper_burst,lgtm_stamp|inbox|수량은 다섯이야.
quiet_broom|먼지 정리 보고|idle|break|broom_sweep,cat_paw,broom_sweep|floor|통로 비웠어.
foam_readout|거품 잔량 보고|alert|panic|fire_extinguisher,fire_extinguisher,sticky_notes|floor|거품 잔량 반이야.
confetti_cleanup|축하 뒤 정리|done|cheer|trophy_confetti,broom_sweep,parcel_box|floor|색종이 정리했어.
cup_packet|종이컵 패킷 검사|research|inspect|paper_cup_phone,magnifying_clue,sticky_notes|desk|누락된 말은 없어.
slow_stretch|정해진 횟수만 스트레칭|idle|break|stretch_yoga,hourglass_wait,stretch_yoga|floor|양쪽 다 폈어.
""",
}

SKITS = (*read_solos(SHARED), *read_pairs(),
         *(skit for character, rows in SIGNATURES.items() for skit in read_solos(rows, character)))
SKIT_BY_ID = {skit.skit_id: skit for skit in SKITS}
PARTNER_SKITS = tuple(skit for skit in SKITS if skit.partner_steps)


@cache
def skits_for_character(character):
    return tuple(skit for skit in SKITS if skit.character in (None, character))


class ShuffleDeck:
    """Draw each eligible card once, and keep the refill boundary fresh."""

    def __init__(self, random):
        self.random = random
        self.piles = {}
        self.last = None

    def draw(self, eligible):
        cards = tuple(eligible)
        if not cards:
            return None
        pile = self.piles.setdefault(cards, [])
        if not pile:
            pile.extend(cards)
            self.random.shuffle(pile)
        if len(pile) > 1 and pile[-1] == self.last:
            pile[-1], pile[-2] = pile[-2], pile[-1]
        self.last = pile.pop()
        return self.last

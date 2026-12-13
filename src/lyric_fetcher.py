import urllib.request
import urllib.parse
import json


class LyricFetcher:
    @staticmethod
    def fetch_lrc(title, artist):
        """
        通过公开通道检索歌曲并无损提取标准的带时间戳滚动歌词数据
        【全平台通用防拦截增强版】
        """
        try:
            query = f"{title} {artist}"
            search_url = f"https://music.163.com/api/search/get/web?s={urllib.parse.quote(query)}&type=1&limit=1"

            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Host': 'music.163.com',
                'Referer': 'https://music.163.com/',
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Connection': 'keep-alive'
            }

            req = urllib.request.Request(search_url, headers=headers)
            with urllib.request.urlopen(req, timeout=3) as response:
                search_res = json.loads(response.read().decode('utf-8'))

            songs = search_res.get("result", {}).get("songs", [])
            if not songs:
                print(f"[Lyric Fetch] 云端未检索到歌曲: {query}")
                return None
            song_id = songs[0].get("id")

            lyric_url = f"https://music.163.com/api/song/lyric?id={song_id}&lv=-1&kv=-1&tv=-1"

            req_lrc = urllib.request.Request(lyric_url, headers=headers)
            with urllib.request.urlopen(req_lrc, timeout=3) as response_lrc:
                lyric_res = json.loads(response_lrc.read().decode('utf-8'))

            raw_lyric = lyric_res.get("lrc", {}).get("lyric", "")
            if not raw_lyric:
                print(f"[Lyric Fetch] 该音轨在云端数据库中没有同步滚动歌词文本")
                return None

            lyric_dict = {}
            for line in raw_lyric.split('\n'):
                line = line.strip()
                if line.startswith('[') and ']' in line:
                    parts = line.split(']', 1)
                    time_str = parts[0][1:]
                    lyric_text = parts[1].strip()

                    try:
                        time_parts = time_str.split(':')
                        if len(time_parts) == 2:
                            minutes = int(time_parts[0])
                            seconds = float(time_parts[1])
                            total_seconds = round(minutes * 60 + seconds, 2)
                            if lyric_text:
                                lyric_dict[total_seconds] = lyric_text
                    except Exception:
                        continue

            print(f"[Lyric Fetch] 成功从云端解密并装载歌词，共计 {len(lyric_dict)} 行")
            return lyric_dict

        except Exception as e:
            print(f"[Lyric Fetch Infrastructure Error] {e}")
            return None
package minimize

import (
	"syscall"
	"time"
)

func accessTime(info *syscall.Stat_t) time.Time {
	return time.Unix(info.Atimespec.Sec, info.Atimespec.Nsec)
}

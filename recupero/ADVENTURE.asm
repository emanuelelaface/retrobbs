; THE LIGHTHOUSE  /  ADVENTURE
; Ricostruzione dal PRG. Nomi e note sono stati aggiunti al disassemblaggio.
; Assemblatore incluso in assemble.py. I testi usano le maiuscole e minuscole leggibili.

INK               = $0286
IRQ_LO            = $0314
IRQ_HI            = $0315
INPUT             = $033c
BASIC_RESTART     = $a659
PRINT_STRING      = $ab1e
VIC_CTRL1         = $d011
RASTER            = $d012
VIC_CTRL2         = $d016
VIC_MEM           = $d018
VIC_IRQ           = $d019
VIC_IMR           = $d01a
BORDER            = $d020
BACKGROUND        = $d021
CIA1_PRA          = $dc00
CIA1_PRB          = $dc01
CIA1_ICR          = $dc0d
CIA2_PRA          = $dd00
CIA2_ICR          = $dd0d
CLEAR_SCREEN      = $e544
IRQ_END           = $ea31
READST            = $ffb7
SETLFS            = $ffba
SETNAM            = $ffbd
OPEN              = $ffc0
CLOSE             = $ffc3
CHKIN             = $ffc6
CLRCHN            = $ffcc
CHRIN             = $ffcf
CHROUT            = $ffd2
LOAD              = $ffd5
PLOT              = $fff0

* = $0801

; Riga BASIC con SYS 2304. Il file PRG inizia con il caricamento a $0801.
basic_sys_2304:    ; $0801
    !byte $0b,$08,$0a,$00,$9e,$32,$33,$30,$34,$00,$00,$00
    !fill 243, 0

; Avvio. Mostra il titolo e attende SPAZIO per entrare nella prima scena.
start:    ; $0900
    LDA #$00
    STA BORDER
    STA BACKGROUND
    JSR show_cover
    JSR prologue
    JSR wait_begin
    JSR show_picture
    JSR enable_split
    JSR bitmap_mode
    JSR describe_room
    JSR prompt

; Ciclo principale. Legge il comando e aggiorna la luce dopo ogni turno.
game_loop:    ; $0920
    JSR read_line
    JSR upper_case
    JSR parse_command
    JSR advance_turn
    JSR prompt
    JMP game_loop

print_if_here:    ; $0932
    PHA
    LDY #$00
    LDA ($fb),Y
    STA $02
    PLA
    CMP $02
    BNE L0945
    LDA $fd
    LDY $fe
    JSR PRINT_STRING
L0945:    ; $0945
    RTS

print_message:    ; $0946
    PHA
    TYA
    PHA
    LDA #$0d
    JSR CHROUT
    PLA
    TAY
    PLA
    JSR PRINT_STRING
    RTS

prompt:    ; $0955
    LDA #<txt_13ac                  ; >
    LDY #>txt_13ac
    JSR print_message
    JSR refresh_status
    RTS

; Buffer da 18 caratteri a $033c. Il port accetta anche le parole più lunghe.
read_line:    ; $0960
    LDX #$00
L0962:    ; $0962
    JSR CHRIN
    CMP #$0d
    BEQ L0980
    CMP #$14
    BEQ L0978
    STA INPUT,X
    INX
    CPX #$12
    BNE L0962
    JMP L0980
L0978:    ; $0978
    CPX #$00
    BEQ L0962
    DEX
    JMP L0962
L0980:    ; $0980
    LDA #$00
    STA INPUT,X
    RTS

upper_case:    ; $0986
    LDX #$00
L0988:    ; $0988
    LDA INPUT,X
    BEQ L09a0
    CMP #$41
    BMI L099b
    CMP #$5a
    BPL L099b
    CLC
    ADC #$80
    STA INPUT,X
L099b:    ; $099b
    INX
    CPX #$12
    BNE L0988
L09a0:    ; $09a0
    RTS

; Ricerca lineare nella tabella dei comandi. Salto indiretto alla routine trovata.
parse_command:    ; $09a1
    LDA current_room
    CMP #$22
    BNE L09a8
L09a8:    ; $09a8
    LDA won
    BEQ L09b5
    LDA #<txt_2426                  ; The seal stands; nothing passes through.
    LDY #>txt_2426
    JSR print_message
    RTS
L09b5:    ; $09b5
    LDA #<command_table
    STA $10
    LDA #>command_table
    STA $11
L09bd:    ; $09bd
    LDY #$00
    LDA ($10),Y
    STA $fb
    INY
    LDA ($10),Y
    STA $fc
    ORA $fb
    BEQ L09ed
    JSR compare_command
    BEQ L09df
    CLC
    LDA $10
    ADC #$04
    STA $10
    BCC L09bd
    INC $11
    JMP L09bd
L09df:    ; $09df
    LDY #$02
    LDA ($10),Y
    STA $fd
    INY
    LDA ($10),Y
    STA $fe
    JMP ($00fd)
L09ed:    ; $09ed
    JSR unknown_command
    RTS
    JMP L09f4
L09f4:    ; $09f4
    LDA #<txt_282e                  ; I don't see anything unusual.
    LDY #>txt_282e
    JSR print_message
    RTS

compare_command:    ; $09fc
    LDY #$00
L09fe:    ; $09fe
    LDA INPUT,Y
    BEQ L0a0b
    CMP ($fb),Y
    BNE L0a0f
    INY
    JMP L09fe
L0a0b:    ; $0a0b
    LDA ($fb),Y
    BEQ L0a12
L0a0f:    ; $0a0f
    LDA #$01
    RTS
L0a12:    ; $0a12
    LDA #$00
    RTS

cmd_look:    ; $0a15
    JSR loading
    JSR describe_room
    RTS

cmd_inventory:    ; $0a1c
    JSR show_inventory
    RTS

cmd_take_key:    ; $0a20
    LDA current_room
    CMP key_pos
    BNE L0a31
    LDA #$ff
    STA key_pos
    JSR sub_1324
    RTS
L0a31:    ; $0a31
    JSR sub_1364
    RTS

cmd_drop_key:    ; $0a35
    LDA key_pos
    CMP #$ff
    BNE L0a46
    LDA current_room
    STA key_pos
    JSR sub_132c
    RTS
L0a46:    ; $0a46
    JSR sub_136c
    RTS

cmd_take_lamp:    ; $0a4a
    LDA current_room
    CMP lamp_pos
    BNE L0a5b
    LDA #$ff
    STA lamp_pos
    JSR sub_1374
    RTS
L0a5b:    ; $0a5b
    JSR sub_1384
    RTS

cmd_drop_lamp:    ; $0a5f
    LDA lamp_pos
    CMP #$ff
    BNE L0a70
    LDA current_room
    STA lamp_pos
    JSR sub_137c
    RTS
L0a70:    ; $0a70
    JSR sub_138c
    RTS

cmd_examine_key:    ; $0a74
    LDA key_pos
    CMP #$ff
    BEQ L0a83
    LDA #<txt_1c1c                  ; You don't have the key.
    LDY #>txt_1c1c
    JSR print_message
    RTS
L0a83:    ; $0a83
    LDA #<txt_1bf7                  ; A heavy iron key, cold with sea air.
    LDY #>txt_1bf7
    JSR print_message
    RTS

cmd_examine_lamp:    ; $0a8b
    LDA lamp_pos
    CMP #$ff
    BEQ L0a9a
    LDA #<txt_1c76                  ; You don't have the lamp.
    LDY #>txt_1c76
    JSR print_message
    RTS
L0a9a:    ; $0a9a
    LDA #<txt_1c34                  ; An old lamp. Its glass is cloudy but it still gives steady light.
    LDY #>txt_1c34
    JSR print_message
    RTS

cmd_examine_medallion:    ; $0aa2
    LDA medallion_pos
    CMP #$ff
    BEQ L0ab1
    LDA #<txt_1cda                  ; You don't have the medallion.
    LDY #>txt_1cda
    JSR print_message
    RTS
L0ab1:    ; $0ab1
    LDA #<txt_1c8f                  ; A salt-stained medallion, warm despite the cold. Its edge is worn smooth.
    LDY #>txt_1c8f
    JSR print_message
    RTS

cmd_examine_hammer:    ; $0ab9
    LDA hammer_pos
    CMP #$ff
    BEQ L0ac8
    LDA #<txt_1d21                  ; You don't have the hammer.
    LDY #>txt_1d21
    JSR print_message
    RTS
L0ac8:    ; $0ac8
    LDA #<txt_1cf8                  ; A short iron hammer, heavy for its size.
    LDY #>txt_1cf8
    JSR print_message
    RTS

cmd_examine_crystal:    ; $0ad0
    LDA crystal_pos
    CMP #$ff
    BEQ L0adf
    LDA #<txt_1d79                  ; You don't have the crystal.
    LDY #>txt_1d79
    JSR print_message
    RTS
L0adf:    ; $0adf
    LDA #<txt_1d3c                  ; A dark crystal that drinks in light. It feels wrong to hold.
    LDY #>txt_1d3c
    JSR print_message
    RTS

cmd_examine_log:    ; $0ae7
    LDA log_pos
    CMP #$ff
    BEQ L0af6
    LDA #<txt_1dd5                  ; You don't have the log.
    LDY #>txt_1dd5
    JSR print_message
    RTS
L0af6:    ; $0af6
    LDA #<txt_1d95                  ; A torn page from the keeper's log. The ink is smeared by damp.
    LDY #>txt_1d95
    JSR print_message
    RTS

cmd_examine_oil:    ; $0afe
    LDA oil_pos
    CMP #$ff
    BEQ L0b0d
    LDA #<txt_1e11                  ; You don't have the oil.
    LDY #>txt_1e11
    JSR print_message
    RTS
L0b0d:    ; $0b0d
    LDA #<txt_1ded                  ; A small oil can, dented but usable.
    LDY #>txt_1ded
    JSR print_message
    RTS

cmd_take_handle:    ; $0b15
    LDA current_room
    CMP handle_pos
    BNE L0b2a
    LDA #$ff
    STA handle_pos
    LDA #<txt_1e29                  ; You take the handle.
    LDY #>txt_1e29
    JSR print_message
    RTS
L0b2a:    ; $0b2a
    LDA #<txt_1e53                  ; The handle is not here.
    LDY #>txt_1e53
    JSR print_message
    RTS

cmd_drop_handle:    ; $0b32
    LDA handle_pos
    CMP #$ff
    BNE L0b47
    LDA current_room
    STA handle_pos
    LDA #<txt_1e3e                  ; You drop the handle.
    LDY #>txt_1e3e
    JSR print_message
    RTS
L0b47:    ; $0b47
    LDA #<txt_1e6b                  ; You don't have the handle.
    LDY #>txt_1e6b
    JSR print_message
    RTS

cmd_use_handle:    ; $0b4f
    LDA current_room
    CMP #$1e
    BEQ L0b5e
    LDA #<txt_1e86                  ; There's nothing here to use the handle on.
    LDY #>txt_1e86
    JSR print_message
    RTS
L0b5e:    ; $0b5e
    LDA handle_pos
    CMP #$ff
    BEQ L0b6d
    LDA #<txt_1eb2                  ; You need the handle first.
    LDY #>txt_1eb2
    JSR print_message
    RTS
L0b6d:    ; $0b6d
    LDA bucket_raised
    BNE L0b84
    LDA #$01
    STA bucket_raised
    LDA #$1e
    STA medallion_pos
    LDA #<txt_1ecd                  ; You fit the handle and wind. The bucket rises. Something glints inside.
    LDY #>txt_1ecd
    JSR print_message
    RTS
L0b84:    ; $0b84
    LDA #<txt_1f15                  ; You wind the bucket up again. Nothing new comes up.
    LDY #>txt_1f15
    JSR print_message
    RTS

cmd_take_medallion:    ; $0b8c
    LDA current_room
    CMP medallion_pos
    BNE L0ba1
    LDA #$ff
    STA medallion_pos
    LDA #<txt_1f4b                  ; You take the medallion.
    LDY #>txt_1f4b
    JSR print_message
    RTS
L0ba1:    ; $0ba1
    LDA #<txt_1f7b                  ; The medallion is not here.
    LDY #>txt_1f7b
    JSR print_message
    RTS

cmd_drop_medallion:    ; $0ba9
    LDA medallion_pos
    CMP #$ff
    BNE L0bbe
    LDA current_room
    STA medallion_pos
    LDA #<txt_1f63                  ; You drop the medallion.
    LDY #>txt_1f63
    JSR print_message
    RTS
L0bbe:    ; $0bbe
    LDA #<txt_1f96                  ; You don't have the medallion.
    LDY #>txt_1f96
    JSR print_message
    RTS

cmd_use_medallion:    ; $0bc6
    LDA current_room
    CMP #$19
    BEQ L0bd5
    LDA #<txt_1fb4                  ; You can't use that here.
    LDY #>txt_1fb4
    JSR print_message
    RTS
L0bd5:    ; $0bd5
    LDA medallion_pos
    CMP #$ff
    BEQ L0be4
    LDA #<txt_1fcd                  ; You need the medallion first.
    LDY #>txt_1fcd
    JSR print_message
    RTS
L0be4:    ; $0be4
    LDA altar_open
    BNE L0bfb
    LDA #$01
    STA altar_open
    LDA #$19
    STA hammer_pos
    LDA #<txt_1feb                  ; You press the medallion to the altar. Stone shifts. A heavy hammer rests i
    LDY #>txt_1feb
    JSR print_message
    RTS
L0bfb:    ; $0bfb
    LDA #<txt_2044                  ; The altar is already open.
    LDY #>txt_2044
    JSR print_message
    RTS

cmd_take_hammer:    ; $0c03
    LDA current_room
    CMP hammer_pos
    BNE L0c18
    LDA #$ff
    STA hammer_pos
    LDA #<txt_205f                  ; You take the hammer.
    LDY #>txt_205f
    JSR print_message
    RTS
L0c18:    ; $0c18
    LDA #<txt_2089                  ; The hammer is not here.
    LDY #>txt_2089
    JSR print_message
    RTS

cmd_drop_hammer:    ; $0c20
    LDA hammer_pos
    CMP #$ff
    BNE L0c35
    LDA current_room
    STA hammer_pos
    LDA #<txt_2074                  ; You drop the hammer.
    LDY #>txt_2074
    JSR print_message
    RTS
L0c35:    ; $0c35
    LDA #<txt_20a1                  ; You don't have the hammer.
    LDY #>txt_20a1
    JSR print_message
    RTS

cmd_use_hammer:    ; $0c3d
    LDA current_room
    CMP #$17
    BEQ L0c4c
    LDA #<txt_20bc                  ; You can't use the hammer here.
    LDY #>txt_20bc
    JSR print_message
    RTS
L0c4c:    ; $0c4c
    LDA hammer_pos
    CMP #$ff
    BEQ L0c5b
    LDA #<txt_20db                  ; You need the hammer first.
    LDY #>txt_20db
    JSR print_message
    RTS
L0c5b:    ; $0c5b
    LDA rock_broken
    BNE L0c72
    LDA #$01
    STA rock_broken
    LDA #$17
    STA crystal_pos
    LDA #<txt_20f6                  ; You strike the wall with the hammer. Rock splits; a dark crystal gleams.
    LDY #>txt_20f6
    JSR print_message
    RTS
L0c72:    ; $0c72
    LDA #<txt_2142                  ; The rock is already broken open.
    LDY #>txt_2142
    JSR print_message
    RTS

cmd_take_crystal:    ; $0c7a
    LDA current_room
    CMP crystal_pos
    BNE L0c8f
    LDA #$ff
    STA crystal_pos
    LDA #<txt_2163                  ; You take the crystal. It feels cold.
    LDY #>txt_2163
    JSR print_message
    RTS
L0c8f:    ; $0c8f
    LDA #<txt_219e                  ; The crystal is not here.
    LDY #>txt_219e
    JSR print_message
    RTS

cmd_drop_crystal:    ; $0c97
    LDA crystal_pos
    CMP #$ff
    BNE L0cac
    LDA current_room
    STA crystal_pos
    LDA #<txt_2188                  ; You drop the crystal.
    LDY #>txt_2188
    JSR print_message
    RTS
L0cac:    ; $0cac
    LDA #<txt_21b7                  ; You don't have the crystal.
    LDY #>txt_21b7
    JSR print_message
    RTS

cmd_use_crystal:    ; $0cb4
    LDA current_room
    CMP #$08
    BEQ L0cc3
    LDA #<txt_21d3                  ; This isn't the place.
    LDY #>txt_21d3
    JSR print_message
    RTS
L0cc3:    ; $0cc3
    LDA crystal_pos
    CMP #$ff
    BEQ L0cd2
    LDA #<txt_21e9                  ; You need the crystal first.
    LDY #>txt_21e9
    JSR print_message
    RTS
L0cd2:    ; $0cd2
    LDA bell_rung
    BNE L0ce4
    LDA #$01
    STA beam_aimed
    LDA #<txt_2205                  ; The crystal narrows the beam. It hits the church tower.
    LDY #>txt_2205
    JSR print_message
    RTS
L0ce4:    ; $0ce4
    LDA #$01
    STA won
    JSR show_victory_image
    JSR ending_at_beam
    RTS

cmd_take_log:    ; $0cf0
    LDA current_room
    CMP log_pos
    BNE L0d05
    LDA #$ff
    STA log_pos
    LDA #<txt_22e3                  ; You take the keeper's log.
    LDY #>txt_22e3
    JSR print_message
    RTS
L0d05:    ; $0d05
    LDA #<txt_2310                  ; There's no log here.
    LDY #>txt_2310
    JSR print_message
    RTS

cmd_drop_log:    ; $0d0d
    LDA log_pos
    CMP #$ff
    BNE L0d22
    LDA current_room
    STA log_pos
    LDA #<txt_22fe                  ; You drop the log.
    LDY #>txt_22fe
    JSR print_message
    RTS
L0d22:    ; $0d22
    LDA #<txt_2325                  ; You don't have the log.
    LDY #>txt_2325
    JSR print_message
    RTS

cmd_read_log:    ; $0d2a
    LDA log_pos
    CMP #$ff
    BEQ L0d39
    LDA #<txt_233d                  ; You have nothing to read.
    LDY #>txt_233d
    JSR print_message
    RTS
L0d39:    ; $0d39
    LDA #<txt_2357                  ; KEEPER'S LOG: I do not feel alone here. I see shapes beyond the glass. It 
    LDY #>txt_2357
    JSR print_message
    RTS

cmd_take_oil:    ; $0d41
    LDA current_room
    CMP oil_pos
    BNE L0d56
    LDA #$ff
    STA oil_pos
    LDA #<txt_2481                  ; You take the oil.
    LDY #>txt_2481
    JSR print_message
    RTS
L0d56:    ; $0d56
    LDA #<txt_24a5                  ; There is no oil here.
    LDY #>txt_24a5
    JSR print_message
    RTS

cmd_drop_oil:    ; $0d5e
    LDA oil_pos
    CMP #$ff
    BNE L0d73
    LDA current_room
    STA oil_pos
    LDA #<txt_2493                  ; You drop the oil.
    LDY #>txt_2493
    JSR print_message
    RTS
L0d73:    ; $0d73
    LDA #<txt_24bb                  ; You don't have the oil.
    LDY #>txt_24bb
    JSR print_message
    RTS

cmd_use_oil:    ; $0d7b
    LDA current_room
    CMP #$08
    BEQ L0d8a
    LDA #<txt_24d3                  ; You should only use oil at the lantern room.
    LDY #>txt_24d3
    JSR print_message
    RTS
L0d8a:    ; $0d8a
    LDA oil_pos
    CMP #$ff
    BEQ L0d99
    LDA #<txt_2501                  ; You need oil first.
    LDY #>txt_2501
    JSR print_message
    RTS
L0d99:    ; $0d99
    LDA #$64
    STA light
    LDA #$01
    STA oil_used
    LDA #$fe
    STA oil_pos
    LDA #<txt_2515                  ; You pour in the oil. The lighthouse beam steadies.
    LDY #>txt_2515
    JSR print_message
    RTS

cmd_examine_light:    ; $0db0
    LDA current_room
    CMP #$08
    BEQ L0dbf
    LDA #<txt_2548                  ; You can't judge the lighthouse light from here.
    LDY #>txt_2548
    JSR print_message
    RTS
L0dbf:    ; $0dbf
    LDA light
    CMP #$04
    BCS L0dce
    LDA #<txt_25aa                  ; The light sputters. You must tend it soon.
    LDY #>txt_25aa
    JSR print_message
    RTS
L0dce:    ; $0dce
    LDA #<txt_257b                  ; The light burns steady. For now, it holds.
    LDY #>txt_257b
    JSR print_message
    RTS

cmd_play_again:    ; $0dd6
    LDA current_room
    CMP #$22
    BEQ L0de1
    JSR unknown_command
    RTS
L0de1:    ; $0de1
    JSR reset_game
    JSR loading
    JSR show_picture
    JSR describe_room
    RTS

cmd_exit:    ; $0dee
    LDA current_room
    CMP #$22
    BEQ L0df9
    JSR unknown_command
    RTS
L0df9:    ; $0df9
    JMP BASIC_RESTART

; La scena 35 è temporanea. Al ritorno si ripristina la stanza precedente.
show_victory_image:    ; $0dfc
    LDA current_room
    PHA
    LDA #$23
    STA current_room
    JSR show_picture
    PLA
    STA current_room
    RTS

ending_at_bell:    ; $0e0d
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_25d8                  ; Beam light strikes the bell. Its light
    LDY #>txt_25d8
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2601                  ; spreads across the island.The curse ends
    LDY #>txt_2601
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_262a                  ; the doorway seals.You return to mainland
    LDY #>txt_262a
    JSR PRINT_STRING
    RTS

ending_at_beam:    ; $0e35
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_223f                  ; You raise the crystal to the beam. It
    LDY #>txt_223f
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2268                  ; strikes the bell across the isle. The
    LDY #>txt_2268
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2291                  ; curse ends; the doorway seals.
    LDY #>txt_2291
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_22ba                  ; Game over. You return to mainland.
    LDY #>txt_22ba
    JSR PRINT_STRING
    RTS

; Posizione e stato degli otto oggetti. $fe nascosto, $ff in inventario.
reset_game:    ; $0e69
    LDA #$00
    STA unused_flag
    STA door_open
    STA pier_seen
    STA bucket_raised
    STA altar_open
    STA rock_broken
    STA beam_aimed
    STA bell_rung
    STA won
    STA lost
    STA turns
    STA oil_used
    LDA #$01
    STA locked
    LDA #$09
    STA current_room
    LDA #$00
    STA key_pos
    LDA #$06
    STA lamp_pos
    LDA #$1f
    STA handle_pos
    LDA #$fe
    STA medallion_pos
    STA hammer_pos
    STA crystal_pos
    STA oil_pos
    LDA #$06
    STA log_pos
    LDA #$1e
    STA light
    RTS

cmd_unlock_door:    ; $0ec1
    LDA current_room
    CMP #$04
    BEQ L0ed0
    CMP #$05
    BEQ L0ed0
    JSR sub_135c
    RTS
L0ed0:    ; $0ed0
    LDA key_pos
    CMP #$ff
    BNE L0ee0
    LDA #$00
    STA locked
    JSR sub_133c
    RTS
L0ee0:    ; $0ee0
    JSR sub_1334
    RTS

cmd_open_door:    ; $0ee4
    LDA current_room
    CMP #$04
    BEQ L0ef3
    CMP #$05
    BEQ L0ef3
    JSR sub_135c
    RTS
L0ef3:    ; $0ef3
    LDA locked
    BNE L0f01
    LDA #$01
    STA door_open
    JSR sub_1344
    RTS
L0f01:    ; $0f01
    JSR sub_134c
    RTS

cmd_go_door:    ; $0f05
    LDA current_room
    CMP #$04
    BEQ L0f14
    CMP #$05
    BEQ L0f14
    JSR sub_135c
    RTS
L0f14:    ; $0f14
    LDA door_open
    BEQ L0f3d
    LDA current_room
    CMP #$04
    BEQ L0f25
    CMP #$05
    BEQ L0f31
    RTS
L0f25:    ; $0f25
    LDA #$05
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L0f31:    ; $0f31
    LDA #$04
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L0f3d:    ; $0f3d
    JSR sub_1354
    RTS

cmd_go_cave:    ; $0f41
    JSR sub_1394
    RTS

cmd_go_passage:    ; $0f45
    LDA lamp_pos
    CMP #$ff
    BEQ L0f54
    LDA #<txt_23ee                  ; It's too dark to find any passage without a lamp.
    LDY #>txt_23ee
    JSR print_message
    RTS
L0f54:    ; $0f54
    LDA current_room
    CMP #$18
    BEQ L0f67
    CMP #$17
    BEQ L0f73
    LDA #<txt_23d4                  ; There is no passage here.
    LDY #>txt_23d4
    JSR print_message
    RTS
L0f67:    ; $0f67
    LDA #$17
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L0f73:    ; $0f73
    LDA #$18
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS

cmd_go_cottage:    ; $0f7f
    LDA current_room
    CMP #$1b
    BNE L0f92
    LDA #$1f
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L0f92:    ; $0f92
    LDA #<txt_27f9                  ; You're not at the cottage.
    LDY #>txt_27f9
    JSR print_message
    RTS

cmd_go_bedroom:    ; $0f9a
    LDA current_room
    CMP #$1f
    BNE L0fad
    LDA #$20
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L0fad:    ; $0fad
    LDA #<txt_2814                  ; There is no bedroom here.
    LDY #>txt_2814
    JSR print_message
    RTS

cmd_go_doorway:    ; $0fb5
    JSR sub_135c
    RTS

cmd_go_church:    ; $0fb9
    LDA current_room
    CMP #$0b
    BNE L0fcc
    LDA #$0d
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L0fcc:    ; $0fcc
    LDA #<txt_2867                  ; You're not at the church.
    LDY #>txt_2867
    JSR print_message
    RTS

cmd_go_lighthouse:    ; $0fd4
    LDA current_room
    CMP #$00
    BEQ L0fe2
    CMP #$0b
    BEQ L0fee
    JMP L0ffa
L0fe2:    ; $0fe2
    LDA #$04
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L0fee:    ; $0fee
    LDA #$00
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L0ffa:    ; $0ffa
    LDA #<txt_2881                  ; You're not at the lighthouse.
    LDY #>txt_2881
    JSR print_message
    RTS

cmd_go_tower:    ; $1002
    LDA current_room
    CMP #$0d
    BEQ L1015
    CMP #$19
    BEQ L1015
    LDA #<txt_289f                  ; You're not at the church.
    LDY #>txt_289f
    JSR print_message
    RTS
L1015:    ; $1015
    LDA #$21
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS

cmd_go_well:    ; $1021
    LDA current_room
    CMP #$0d
    BNE L1034
    LDA #$1e
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L1034:    ; $1034
    LDA #<txt_28b9                  ; There is no well here.
    LDY #>txt_28b9
    JSR print_message
    RTS

cmd_go_rope:    ; $103c
    LDA current_room
    CMP #$1c
    BNE L104f
    LDA #$1d
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L104f:    ; $104f
    LDA #<txt_28d0                  ; There's no rope here.
    LDY #>txt_28d0
    JSR print_message
    RTS

cmd_go_beach:    ; $1057
    LDA current_room
    CMP #$18
    BEQ L1062
    JSR sub_139c
    RTS
L1062:    ; $1062
    LDA #$0c
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS

; Scrive le direzioni sulla destra della riga 13.
show_exits:    ; $106e
    LDA #$28
    STA exits_column
    LDX #$00
    LDA #$00
    STA $0c
    STA $06
L107b:    ; $107b
    CPX #$9c
    BCS L10a2
    LDA exits,X
    CMP #$ff
    BEQ L10a2
    CMP current_room
    BNE L109b
    LDA exits+1,X
    LDY $0c
    STA $0006,Y
    INC $0c
    LDA $0c
    CMP #$06
    BCS L10a2
L109b:    ; $109b
    INX
    INX
    INX
    INX
    JMP L107b
L10a2:    ; $10a2
    LDA $0c
    BEQ L10dd
    ASL A
    SEC
    SBC #$01
    STA $04
    LDA #$28
    SEC
    SBC $04
    TAY
    STY exits_column
    LDX #$0d
    CLC
    JSR PLOT
    LDA #$12
    JSR CHROUT
    LDX #$00
L10c2:    ; $10c2
    CPX $0c
    BCS L10d8
    CPX #$00
    BEQ L10cf
    LDA #$20
    JSR CHROUT
L10cf:    ; $10cf
    LDA $06,X
    JSR CHROUT
    INX
    JMP L10c2
L10d8:    ; $10d8
    LDA #$92
    JSR CHROUT
L10dd:    ; $10dd
    RTS

status_color:    ; $10de
    LDA INK
    STA old_color
    LDA #$07
    STA INK
    RTS

restore_color:    ; $10ea
    LDA old_color
    STA INK
    RTS

clear_status:    ; $10f1
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #$12
    JSR CHROUT
    LDX #$28
L1100:    ; $1100
    LDA #$20
    JSR CHROUT
    DEX
    BNE L1100
    LDA #$92
    JSR CHROUT
    RTS

refresh_status:    ; $110e
    PHA
    TXA
    PHA
    TYA
    PHA
    SEC
    JSR PLOT
    STX cursor_row
    STY cursor_column
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    JSR draw_light
    LDA title_lo
    ORA title_hi
    BEQ L113f
    LDA title_lo
    LDY title_hi
    JSR PRINT_STRING
L113f:    ; $113f
    JSR show_exits
    JSR restore_color
    LDX cursor_row
    LDY cursor_column
    CLC
    JSR PLOT
    PLA
    TAY
    PLA
    TAX
    PLA
    RTS

draw_light:    ; $1155
    LDA #$92
    JSR CHROUT
    LDA INK
    PHA
    JSR light_color
    STA INK
    LDA #$a6
    JSR CHROUT
    PLA
    STA INK
    LDA #$12
    JSR CHROUT
    LDA #$20
    JSR CHROUT
    LDA #$92
    JSR CHROUT
    RTS

; Colore della spia in funzione della luce rimasta.
light_color:    ; $117d
    LDA light
    BEQ L11a1
    CMP #$1e
    BCS L1195
    CMP #$14
    BCS L1198
    CMP #$0a
    BCS L119b
    CMP #$04
    BCS L119e
    LDA #$0b
    RTS
L1195:    ; $1195
    LDA #$01
    RTS
L1198:    ; $1198
    LDA #$07
    RTS
L119b:    ; $119b
    LDA #$0f
    RTS
L119e:    ; $119e
    LDA #$0c
    RTS
L11a1:    ; $11a1
    LDA #$00
    RTS

cmd_n:    ; $11a4
    LDA word_n
    CMP #$41
    BMI L11b2
    CMP #$5a
    BPL L11b2
    CLC
    ADC #$80
L11b2:    ; $11b2
    JMP walk

cmd_e:    ; $11b5
    LDA word_e
    CMP #$41
    BMI L11c3
    CMP #$5a
    BPL L11c3
    CLC
    ADC #$80
L11c3:    ; $11c3
    JMP walk

cmd_s:    ; $11c6
    LDA word_s
    CMP #$41
    BMI L11d4
    CMP #$5a
    BPL L11d4
    CLC
    ADC #$80
L11d4:    ; $11d4
    JMP walk

cmd_w:    ; $11d7
    LDA word_w
    CMP #$41
    BMI L11e5
    CMP #$5a
    BPL L11e5
    CLC
    ADC #$80
L11e5:    ; $11e5
    JMP walk

cmd_u:    ; $11e8
    LDA word_u
    CMP #$41
    BMI L11f6
    CMP #$5a
    BPL L11f6
    CLC
    ADC #$80
L11f6:    ; $11f6
    JMP walk

cmd_d:    ; $11f9
    LDA word_d
    CMP #$41
    BMI L1207
    CMP #$5a
    BPL L1207
    CLC
    ADC #$80
L1207:    ; $1207
    JMP walk

walk:    ; $120a
    STA $fd
    LDX #$00
L120e:    ; $120e
    CPX #$9c
    BCS L1239
    LDA exits,X
    CMP #$ff
    BEQ L1239
    CMP current_room
    BNE L1232
    LDA exits+1,X
    CMP $fd
    BNE L1232
    LDA exits+2,X
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
L1232:    ; $1232
    INX
    INX
    INX
    INX
    JMP L120e
L1239:    ; $1239
    LDA #<txt_28e6                  ; You can't go that way.
    LDY #>txt_28e6
    JSR print_message
    RTS
    LDX #$00
L1243:    ; $1243
    CPX #$20
    BCS L1286
    LDA items_table,X
    STA $fb
    LDA items_table+1,X
    STA $fc
    LDA items_table+2,X
    STA $05
    LDA items_table+3,X
    STA $fd
    LDA items_table+4,X
    STA $fe
    LDA current_room
    CMP $05
    BNE L127e
    LDY #$00
    LDA ($fb),Y
    CMP #$ff
    BEQ L127e
    CMP $05
    BNE L127e
    TXA
    PHA
    LDA $fd
    LDY $fe
    JSR PRINT_STRING
    PLA
    TAX
L127e:    ; $127e
    INX
    INX
    INX
    INX
    INX
    JMP L1243
L1286:    ; $1286
    RTS

show_inventory:    ; $1287
    LDA #$0d
    JSR CHROUT
    LDA #<txt_28fd                  ; You are carrying:
    LDY #>txt_28fd
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDX #$00
    LDA #$00
    STA $04
L129e:    ; $129e
    CPX #$20
    BCS L12d4
    LDA inventory_table,X
    STA $fb
    LDA inventory_table+1,X
    STA $fc
    LDY #$00
    LDA ($fb),Y
    CMP #$ff
    BNE L12cd
    LDA #$01
    STA $04
    LDA inventory_table+2,X
    STA $fd
    LDA inventory_table+3,X
    STA $fe
    TXA
    PHA
    LDA $fd
    LDY $fe
    JSR PRINT_STRING
    PLA
    TAX
L12cd:    ; $12cd
    INX
    INX
    INX
    INX
    JMP L129e
L12d4:    ; $12d4
    LDA $04
    BNE L12df
    LDA #<txt_2960                  ; Nothing.
    LDY #>txt_2960
    JSR PRINT_STRING
L12df:    ; $12df
    RTS

; Il numero di stanza seleziona un indirizzo nella tabella room_table.
describe_room:    ; $12e0
    LDA #$0d
    JSR CHROUT
    LDA current_room
    ASL A
    TAX
    CPX #$46
    BCS L12fb
    LDA room_table,X
    STA $fd
    LDA room_table+1,X
    STA $fe
    JMP ($00fd)
L12fb:    ; $12fb
    JMP room_00_lighthouse_steps

unknown_command:    ; $12fe
    LDA #<txt_285e                  ; EXAMINE
    STA $fb
    LDA #>txt_285e
    STA $fc
    LDY #$00
L1308:    ; $1308
    LDA ($fb),Y
    BEQ L1314
    CMP INPUT,Y
    BNE L131c
    INY
    BNE L1308
L1314:    ; $1314
    LDA #<txt_284c                  ; I don't see that.
    LDY #>txt_284c
    JSR print_message
    RTS
L131c:    ; $131c
    LDA #<txt_2969                  ; I don't understand.
    LDY #>txt_2969
    JSR print_message
    RTS

sub_1324:    ; $1324
    LDA #<txt_1aca                  ; You take the key.
    LDY #>txt_1aca
    JSR print_message
    RTS

sub_132c:    ; $132c
    LDA #<txt_1adc                  ; You drop the key.
    LDY #>txt_1adc
    JSR print_message
    RTS

sub_1334:    ; $1334
    LDA #<txt_1aee                  ; you don't have a key.
    LDY #>txt_1aee
    JSR print_message
    RTS

sub_133c:    ; $133c
    LDA #<txt_1b04                  ; You unlock the door.
    LDY #>txt_1b04
    JSR print_message
    RTS

sub_1344:    ; $1344
    LDA #<txt_1b19                  ; You open the door.
    LDY #>txt_1b19
    JSR print_message
    RTS

sub_134c:    ; $134c
    LDA #<txt_1b2c                  ; The door is still locked.
    LDY #>txt_1b2c
    JSR print_message
    RTS

sub_1354:    ; $1354
    LDA #<txt_1b46                  ; The door is not opened.
    LDY #>txt_1b46
    JSR print_message
    RTS

sub_135c:    ; $135c
    LDA #<txt_1b5e                  ; There is no door here.
    LDY #>txt_1b5e
    JSR print_message
    RTS

sub_1364:    ; $1364
    LDA #<txt_1b75                  ; The key is not here.
    LDY #>txt_1b75
    JSR print_message
    RTS

sub_136c:    ; $136c
    LDA #<txt_1b8a                  ; You don't have the key.
    LDY #>txt_1b8a
    JSR print_message
    RTS

sub_1374:    ; $1374
    LDA #<txt_1ba2                  ; You take the lamp.
    LDY #>txt_1ba2
    JSR print_message
    RTS

sub_137c:    ; $137c
    LDA #<txt_1bb5                  ; You drop the lamp.
    LDY #>txt_1bb5
    JSR print_message
    RTS

sub_1384:    ; $1384
    LDA #<txt_1bc8                  ; The lamp is not here.
    LDY #>txt_1bc8
    JSR print_message
    RTS

sub_138c:    ; $138c
    LDA #<txt_1bde                  ; You don't have the lamp.
    LDY #>txt_1bde
    JSR print_message
    RTS

sub_1394:    ; $1394
    LDA #<txt_27ca                  ; There is no cave here.
    LDY #>txt_27ca
    JSR print_message
    RTS

sub_139c:    ; $139c
    LDA #<txt_27e1                  ; There is no beach here.
    LDY #>txt_27e1
    JSR print_message
    RTS

sub_13a4:    ; $13a4
    LDA #<txt_13b7                  ; LOADING - PLEASE WAIT...
    LDY #>txt_13b7
    JSR print_message
    RTS

; Stringhe PETSCII terminate da zero. Gli spazi interni riproducono il disco.
txt_13ac:    ; $13ac
    !byte $0e,$08
    !pet "> "
    !byte $00
word_image:    ; $13b1
    !pet "IMAGE"
    !byte $00
txt_13b7:    ; $13b7
    !byte $0e,$08
    !pet "LOADING - PLEASE WAIT..."
    !byte $00
word_look:    ; $13d2
    !pet "LOOK"
    !byte $00
word_inventory:    ; $13d7
    !pet "INVENTORY"
    !byte $00
word_take_key:    ; $13e1
    !pet "TAKE KEY"
    !byte $00
word_drop_key:    ; $13ea
    !pet "DROP KEY"
    !byte $00
word_take_lamp:    ; $13f3
    !pet "TAKE LAMP"
    !byte $00
word_drop_lamp:    ; $13fd
    !pet "DROP LAMP"
    !byte $00
word_examine_key:    ; $1407
    !pet "EXAMINE KEY"
    !byte $00
word_examine_lamp:    ; $1413
    !pet "EXAMINE LAMP"
    !byte $00
word_examine_medallion:    ; $1420
    !pet "EXAMINE MEDALLION"
    !byte $00
word_examine_hammer:    ; $1432
    !pet "EXAMINE HAMMER"
    !byte $00
word_examine_crystal:    ; $1441
    !pet "EXAMINE CRYSTAL"
    !byte $00
word_examine_log:    ; $1451
    !pet "EXAMINE LOG"
    !byte $00
word_examine_oil:    ; $145d
    !pet "EXAMINE OIL"
    !byte $00
word_take_handle:    ; $1469
    !pet "TAKE HANDLE"
    !byte $00
word_drop_handle:    ; $1475
    !pet "DROP HANDLE"
    !byte $00
word_use_handle:    ; $1481
    !pet "USE HANDLE"
    !byte $00
word_take_medallion:    ; $148c
    !pet "TAKE MEDALLION"
    !byte $00
word_drop_medallion:    ; $149b
    !pet "DROP MEDALLION"
    !byte $00
word_use_medallion:    ; $14aa
    !pet "USE MEDALLION"
    !byte $00
word_take_hammer:    ; $14b8
    !pet "TAKE HAMMER"
    !byte $00
word_drop_hammer:    ; $14c4
    !pet "DROP HAMMER"
    !byte $00
word_use_hammer:    ; $14d0
    !pet "USE HAMMER"
    !byte $00
word_take_crystal:    ; $14db
    !pet "TAKE CRYSTAL"
    !byte $00
word_drop_crystal:    ; $14e8
    !pet "DROP CRYSTAL"
    !byte $00
word_use_crystal:    ; $14f5
    !pet "USE CRYSTAL"
    !byte $00
word_take_log:    ; $1501
    !pet "TAKE LOG"
    !byte $00
word_drop_log:    ; $150a
    !pet "DROP LOG"
    !byte $00
word_read_log:    ; $1513
    !pet "READ LOG"
    !byte $00
word_take_oil:    ; $151c
    !pet "TAKE OIL"
    !byte $00
word_drop_oil:    ; $1525
    !pet "DROP OIL"
    !byte $00
word_use_oil:    ; $152e
    !pet "USE OIL"
    !byte $00
word_examine_light:    ; $1536
    !pet "EXAMINE LIGHT"
    !byte $00
word_play_again:    ; $1544
    !pet "PLAY AGAIN"
    !byte $00
word_exit:    ; $154f
    !pet "EXIT"
    !byte $00
word_unlock_door:    ; $1554
    !pet "UNLOCK DOOR"
    !byte $00
word_open_door:    ; $1560
    !pet "OPEN DOOR"
    !byte $00
word_go_door:    ; $156a
    !pet "GO DOOR"
    !byte $00
word_go_doorway:    ; $1572
    !pet "GO DOORWAY"
    !byte $00
word_go_cave:    ; $157d
    !pet "GO CAVE"
    !byte $00
word_go_passage:    ; $1585
    !pet "GO PASSAGE"
    !byte $00
word_go_beach:    ; $1590
    !pet "GO BEACH"
    !byte $00
word_go_cottage:    ; $1599
    !pet "GO COTTAGE"
    !byte $00
word_go_bedroom:    ; $15a4
    !pet "GO BEDROOM"
    !byte $00
word_go_church:    ; $15af
    !pet "GO CHURCH"
    !byte $00
word_go_lighthouse:    ; $15b9
    !pet "GO LIGHTHOUSE"
    !byte $00
word_go_tower:    ; $15c7
    !pet "GO TOWER"
    !byte $00
word_go_well:    ; $15d0
    !pet "GO WELL"
    !byte $00
word_go_rope:    ; $15d8
    !pet "GO ROPE"
    !byte $00
word_pull_rope:    ; $15e0
    !pet "PULL ROPE"
    !byte $00
txt_15ea:    ; $15ea
    !pet "GO NORTH"
    !byte $00
txt_15f3:    ; $15f3
    !pet "NORTH"
    !byte $00
word_n:    ; $15f9
    !pet "N"
    !byte $00
word_e:    ; $15fb
    !pet "E"
    !byte $00
word_s:    ; $15fd
    !pet "S"
    !byte $00
word_w:    ; $15ff
    !pet "W"
    !byte $00
word_u:    ; $1601
    !pet "U"
    !byte $00
word_d:    ; $1603
    !pet "D"
    !byte $00
word_examine_waves:    ; $1605
    !pet "EXAMINE WAVES"
    !byte $00
word_examine_pier:    ; $1613
    !pet "EXAMINE PIER"
    !byte $00
word_examine_boat:    ; $1620
    !pet "EXAMINE BOAT"
    !byte $00
word_examine_sea:    ; $162d
    !pet "EXAMINE SEA"
    !byte $00
word_examine_water:    ; $1639
    !pet "EXAMINE WATER"
    !byte $00
word_examine_seagulls:    ; $1647
    !pet "EXAMINE SEAGULLS"
    !byte $00
word_examine_lighthouse:    ; $1658
    !pet "EXAMINE LIGHTHOUSE"
    !byte $00
word_take_waves:    ; $166b
    !pet "TAKE WAVES"
    !byte $00
word_take_pier:    ; $1676
    !pet "TAKE PIER"
    !byte $00
word_take_boat:    ; $1680
    !pet "TAKE BOAT"
    !byte $00
word_take_sea:    ; $168a
    !pet "TAKE SEA"
    !byte $00
word_take_water:    ; $1693
    !pet "TAKE WATER"
    !byte $00
word_take_seagulls:    ; $169e
    !pet "TAKE SEAGULLS"
    !byte $00
word_take_lighthouse:    ; $16ac
    !pet "TAKE LIGHTHOUSE"
    !byte $00
word_drop_waves:    ; $16bc
    !pet "DROP WAVES"
    !byte $00
word_drop_pier:    ; $16c7
    !pet "DROP PIER"
    !byte $00
word_drop_boat:    ; $16d1
    !pet "DROP BOAT"
    !byte $00
word_drop_sea:    ; $16db
    !pet "DROP SEA"
    !byte $00
word_drop_water:    ; $16e4
    !pet "DROP WATER"
    !byte $00
word_drop_seagulls:    ; $16ef
    !pet "DROP SEAGULLS"
    !byte $00
word_drop_lighthouse:    ; $16fd
    !pet "DROP LIGHTHOUSE"
    !byte $00
word_examine_rocks:    ; $170d
    !pet "EXAMINE ROCKS"
    !byte $00
word_examine_steps:    ; $171b
    !pet "EXAMINE STEPS"
    !byte $00
word_examine_door:    ; $1729
    !pet "EXAMINE DOOR"
    !byte $00
word_examine_handle:    ; $1736
    !pet "EXAMINE HANDLE"
    !byte $00
word_examine_keyhole:    ; $1745
    !pet "EXAMINE KEYHOLE"
    !byte $00
word_examine_staircase:    ; $1755
    !pet "EXAMINE STAIRCASE"
    !byte $00
word_examine_window:    ; $1767
    !pet "EXAMINE WINDOW"
    !byte $00
word_examine_bed:    ; $1776
    !pet "EXAMINE BED"
    !byte $00
word_examine_chair:    ; $1782
    !pet "EXAMINE CHAIR"
    !byte $00
word_examine_table:    ; $1790
    !pet "EXAMINE TABLE"
    !byte $00
word_examine_stove:    ; $179e
    !pet "EXAMINE STOVE"
    !byte $00
word_examine_railing:    ; $17ac
    !pet "EXAMINE RAILING"
    !byte $00
word_examine_view:    ; $17bc
    !pet "EXAMINE VIEW"
    !byte $00
word_examine_sand:    ; $17c9
    !pet "EXAMINE SAND"
    !byte $00
word_examine_cave:    ; $17d6
    !pet "EXAMINE CAVE"
    !byte $00
word_examine_path:    ; $17e3
    !pet "EXAMINE PATH"
    !byte $00
word_examine_church:    ; $17f0
    !pet "EXAMINE CHURCH"
    !byte $00
word_examine_cliffs:    ; $17ff
    !pet "EXAMINE CLIFFS"
    !byte $00
word_examine_opening:    ; $180e
    !pet "EXAMINE OPENING"
    !byte $00
word_examine_walls:    ; $181e
    !pet "EXAMINE WALLS"
    !byte $00
word_examine_bell:    ; $182c
    !pet "EXAMINE BELL"
    !byte $00
word_ring_bell:    ; $1839
    !pet "RING BELL"
    !byte $00
word_examine_markings:    ; $1843
    !pet "EXAMINE MARKINGS"
    !byte $00
word_examine_passage:    ; $1854
    !pet "EXAMINE PASSAGE"
    !byte $00
word_examine_floor:    ; $1864
    !pet "EXAMINE FLOOR"
    !byte $00
word_examine_moss:    ; $1872
    !pet "EXAMINE MOSS"
    !byte $00
word_examine_stalactites:    ; $187f
    !pet "EXAMINE STALACTITES"
    !byte $00
word_examine_pews:    ; $1893
    !pet "EXAMINE PEWS"
    !byte $00
word_examine_altar:    ; $18a0
    !pet "EXAMINE ALTAR"
    !byte $00
word_examine_glass:    ; $18ae
    !pet "EXAMINE GLASS"
    !byte $00
word_examine_trees:    ; $18bc
    !pet "EXAMINE TREES"
    !byte $00
word_examine_cottage:    ; $18ca
    !pet "EXAMINE COTTAGE"
    !byte $00
word_examine_roof:    ; $18da
    !pet "EXAMINE ROOF"
    !byte $00
word_examine_cliff:    ; $18e7
    !pet "EXAMINE CLIFF"
    !byte $00
word_examine_rope:    ; $18f5
    !pet "EXAMINE ROPE"
    !byte $00
word_examine_stake:    ; $1902
    !pet "EXAMINE STAKE"
    !byte $00
word_examine_well:    ; $1910
    !pet "EXAMINE WELL"
    !byte $00
word_examine_bucket:    ; $191d
    !pet "EXAMINE BUCKET"
    !byte $00
word_examine_curb:    ; $192c
    !pet "EXAMINE CURB"
    !byte $00
word_examine_fireplace:    ; $1939
    !pet "EXAMINE FIREPLACE"
    !byte $00
word_examine_wardrobe:    ; $194b
    !pet "EXAMINE WARDROBE"
    !byte $00
word_examine_mirror:    ; $195c
    !pet "EXAMINE MIRROR"
    !byte $00
word_examine_shore:    ; $196b
    !pet "EXAMINE SHORE"
    !byte $00
word_examine_foam:    ; $1979
    !pet "EXAMINE FOAM"
    !byte $00
word_examine_meadow:    ; $1986
    !pet "EXAMINE MEADOW"
    !byte $00
word_examine_seaweed:    ; $1995
    !pet "EXAMINE SEAWEED"
    !byte $00
word_examine_wind:    ; $19a5
    !pet "EXAMINE WIND"
    !byte $00
word_examine_tower:    ; $19b2
    !pet "EXAMINE TOWER"
    !byte $00
word_examine_platform:    ; $19c0
    !pet "EXAMINE PLATFORM"
    !byte $00
word_examine_air:    ; $19d1
    !pet "EXAMINE AIR"
    !byte $00
word_examine_dust:    ; $19dd
    !pet "EXAMINE DUST"
    !byte $00
word_examine_ceiling:    ; $19ea
    !pet "EXAMINE CEILING"
    !byte $00
word_examine_sky:    ; $19fa
    !pet "EXAMINE SKY"
    !byte $00
word_examine_stone:    ; $1a06
    !pet "EXAMINE STONE"
    !byte $00
word_examine_woods:    ; $1a14
    !pet "EXAMINE WOODS"
    !byte $00
word_examine_pools:    ; $1a22
    !pet "EXAMINE POOLS"
    !byte $00
word_examine_hook:    ; $1a30
    !pet "EXAMINE HOOK"
    !byte $00
word_examine_darkness:    ; $1a3d
    !pet "EXAMINE DARKNESS"
    !byte $00
word_examine_blanket:    ; $1a4e
    !pet "EXAMINE BLANKET"
    !byte $00
word_examine_washstand:    ; $1a5e
    !pet "EXAMINE WASHSTAND"
    !byte $00
word_examine_aisle:    ; $1a70
    !pet "EXAMINE AISLE"
    !byte $00
word_examine_doorway:    ; $1a7e
    !pet "EXAMINE DOORWAY"
    !byte $00
word_examine_island:    ; $1a8e
    !pet "EXAMINE ISLAND"
    !byte $00
word_examine_mist:    ; $1a9d
    !pet "EXAMINE MIST"
    !byte $00
word_examine_pilings:    ; $1aaa
    !pet "EXAMINE PILINGS"
    !byte $00
word_examine_windows:    ; $1aba
    !pet "EXAMINE WINDOWS"
    !byte $00
txt_1aca:    ; $1aca
    !pet "You take the key."
    !byte $00
txt_1adc:    ; $1adc
    !pet "You drop the key."
    !byte $00
txt_1aee:    ; $1aee
    !pet "you don't have a key."
    !byte $00
txt_1b04:    ; $1b04
    !pet "You unlock the door."
    !byte $00
txt_1b19:    ; $1b19
    !pet "You open the door."
    !byte $00
txt_1b2c:    ; $1b2c
    !pet "The door is still locked."
    !byte $00
txt_1b46:    ; $1b46
    !pet "The door is not opened."
    !byte $00
txt_1b5e:    ; $1b5e
    !pet "There is no door here."
    !byte $00
txt_1b75:    ; $1b75
    !pet "The key is not here."
    !byte $00
txt_1b8a:    ; $1b8a
    !pet "You don't have the key."
    !byte $00
txt_1ba2:    ; $1ba2
    !pet "You take the lamp."
    !byte $00
txt_1bb5:    ; $1bb5
    !pet "You drop the lamp."
    !byte $00
txt_1bc8:    ; $1bc8
    !pet "The lamp is not here."
    !byte $00
txt_1bde:    ; $1bde
    !pet "You don't have the lamp."
    !byte $00
txt_1bf7:    ; $1bf7
    !pet "A heavy iron key, cold with sea air."
    !byte $00
txt_1c1c:    ; $1c1c
    !pet "You don't have the key."
    !byte $00
txt_1c34:    ; $1c34
    !pet "An old lamp. Its glass is cloudy but it still gives steady light."
    !byte $00
txt_1c76:    ; $1c76
    !pet "You don't have the lamp."
    !byte $00
txt_1c8f:    ; $1c8f
    !pet "A salt-stained medallion, warm despite  the cold. Its edge is worn smooth."
    !byte $00
txt_1cda:    ; $1cda
    !pet "You don't have the medallion."
    !byte $00
txt_1cf8:    ; $1cf8
    !pet "A short iron hammer, heavy for its size."
    !byte $00
txt_1d21:    ; $1d21
    !pet "You don't have the hammer."
    !byte $00
txt_1d3c:    ; $1d3c
    !pet "A dark crystal that drinks in light. It feels wrong to hold."
    !byte $00
txt_1d79:    ; $1d79
    !pet "You don't have the crystal."
    !byte $00
txt_1d95:    ; $1d95
    !pet "A torn page from the keeper's log. The  ink is smeared by damp."
    !byte $00
txt_1dd5:    ; $1dd5
    !pet "You don't have the log."
    !byte $00
txt_1ded:    ; $1ded
    !pet "A small oil can, dented but usable."
    !byte $00
txt_1e11:    ; $1e11
    !pet "You don't have the oil."
    !byte $00
txt_1e29:    ; $1e29
    !pet "You take the handle."
    !byte $00
txt_1e3e:    ; $1e3e
    !pet "You drop the handle."
    !byte $00
txt_1e53:    ; $1e53
    !pet "The handle is not here."
    !byte $00
txt_1e6b:    ; $1e6b
    !pet "You don't have the handle."
    !byte $00
txt_1e86:    ; $1e86
    !pet "There's nothing here to use the handle  on."
    !byte $00
txt_1eb2:    ; $1eb2
    !pet "You need the handle first."
    !byte $00
txt_1ecd:    ; $1ecd
    !pet "You fit the handle and wind. The bucket rises. Something glints inside."
    !byte $00
txt_1f15:    ; $1f15
    !pet "You wind the bucket up again. Nothing   new comes up."
    !byte $00
txt_1f4b:    ; $1f4b
    !pet "You take the medallion."
    !byte $00
txt_1f63:    ; $1f63
    !pet "You drop the medallion."
    !byte $00
txt_1f7b:    ; $1f7b
    !pet "The medallion is not here."
    !byte $00
txt_1f96:    ; $1f96
    !pet "You don't have the medallion."
    !byte $00
txt_1fb4:    ; $1fb4
    !pet "You can't use that here."
    !byte $00
txt_1fcd:    ; $1fcd
    !pet "You need the medallion first."
    !byte $00
txt_1feb:    ; $1feb
    !pet "You press the medallion to the altar.   Stone shifts. A heavy hammer rests       inside."
    !byte $00
txt_2044:    ; $2044
    !pet "The altar is already open."
    !byte $00
txt_205f:    ; $205f
    !pet "You take the hammer."
    !byte $00
txt_2074:    ; $2074
    !pet "You drop the hammer."
    !byte $00
txt_2089:    ; $2089
    !pet "The hammer is not here."
    !byte $00
txt_20a1:    ; $20a1
    !pet "You don't have the hammer."
    !byte $00
txt_20bc:    ; $20bc
    !pet "You can't use the hammer here."
    !byte $00
txt_20db:    ; $20db
    !pet "You need the hammer first."
    !byte $00
txt_20f6:    ; $20f6
    !pet "You strike the wall with the hammer.    Rock splits; a dark crystal gleams."
    !byte $00
txt_2142:    ; $2142
    !pet "The rock is already broken open."
    !byte $00
txt_2163:    ; $2163
    !pet "You take the crystal. It feels cold."
    !byte $00
txt_2188:    ; $2188
    !pet "You drop the crystal."
    !byte $00
txt_219e:    ; $219e
    !pet "The crystal is not here."
    !byte $00
txt_21b7:    ; $21b7
    !pet "You don't have the crystal."
    !byte $00
txt_21d3:    ; $21d3
    !pet "This isn't the place."
    !byte $00
txt_21e9:    ; $21e9
    !pet "You need the crystal first."
    !byte $00
txt_2205:    ; $2205
    !pet "The crystal narrows the beam. It hits   the church tower."
    !byte $00
txt_223f:    ; $223f
    !pet "You raise the crystal to the beam. It   "
    !byte $00
txt_2268:    ; $2268
    !pet "strikes the bell across the isle. The   "
    !byte $00
txt_2291:    ; $2291
    !pet "curse ends; the doorway seals.          "
    !byte $00
txt_22ba:    ; $22ba
    !pet "Game over. You return to mainland.      "
    !byte $00
txt_22e3:    ; $22e3
    !pet "You take the keeper's log."
    !byte $00
txt_22fe:    ; $22fe
    !pet "You drop the log."
    !byte $00
txt_2310:    ; $2310
    !pet "There's no log here."
    !byte $00
txt_2325:    ; $2325
    !pet "You don't have the log."
    !byte $00
txt_233d:    ; $233d
    !pet "You have nothing to read."
    !byte $00
txt_2357:    ; $2357
    !pet "KEEPER'S LOG: I do not feel alone here. I see shapes beyond the glass. It is notsafe. They wait below for the light to fail."
    !byte $00
txt_23d4:    ; $23d4
    !pet "There is no passage here."
    !byte $00
txt_23ee:    ; $23ee
    !pet "It's too dark to find any passage       without a lamp."
    !byte $00
txt_2426:    ; $2426
    !pet "The seal stands; nothing passes through."
    !byte $00
txt_244f:    ; $244f
    !pet "The light is gone. Something moves in   the dark."
    !byte $00
txt_2481:    ; $2481
    !pet "You take the oil."
    !byte $00
txt_2493:    ; $2493
    !pet "You drop the oil."
    !byte $00
txt_24a5:    ; $24a5
    !pet "There is no oil here."
    !byte $00
txt_24bb:    ; $24bb
    !pet "You don't have the oil."
    !byte $00
txt_24d3:    ; $24d3
    !pet "You should only use oil at the lantern  room."
    !byte $00
txt_2501:    ; $2501
    !pet "You need oil first."
    !byte $00
txt_2515:    ; $2515
    !pet "You pour in the oil. The lighthouse beam steadies."
    !byte $00
txt_2548:    ; $2548
    !pet "You can't judge the lighthouse light    from here."
    !byte $00
txt_257b:    ; $257b
    !pet "The light burns steady. For now, it     holds."
    !byte $00
txt_25aa:    ; $25aa
    !pet "The light sputters. You must tend it    soon."
    !byte $00
txt_25d8:    ; $25d8
    !pet "Beam light strikes the bell. Its light  "
    !byte $00
txt_2601:    ; $2601
    !pet "spreads across the island.The curse ends"
    !byte $00
txt_262a:    ; $262a
    !pet "the doorway seals.You return to mainland"
    !byte $00
txt_2653:    ; $2653
    !pet "The lighthouse light is getting dimmer."
    !byte $00
txt_267b:    ; $267b
    !pet "The light dies. The island fills with   footsteps that aren't yours."
    !byte $00
txt_26c0:    ; $26c0
    !pet "Somewhere on the island, a bell tolls   once - though no one pulls the rope."
    !byte $00
txt_270d:    ; $270d
    !pet "A cold wind circles you. For a moment,  you hear voices under the waves."
    !byte $00
txt_2756:    ; $2756
    !pet "The darkness thickens. The lighthouse   light feels thin as paper."
    !byte $00
txt_2799:    ; $2799
    !pet "key"
    !byte $00
txt_279d:    ; $279d
    !pet "lamp"
    !byte $00
txt_27a2:    ; $27a2
    !pet "handle"
    !byte $00
txt_27a9:    ; $27a9
    !pet "medallion"
    !byte $00
txt_27b3:    ; $27b3
    !pet "hammer"
    !byte $00
txt_27ba:    ; $27ba
    !pet "crystal"
    !byte $00
txt_27c2:    ; $27c2
    !pet "log"
    !byte $00
txt_27c6:    ; $27c6
    !pet "oil"
    !byte $00
txt_27ca:    ; $27ca
    !pet "There is no cave here."
    !byte $00
txt_27e1:    ; $27e1
    !pet "There is no beach here."
    !byte $00
txt_27f9:    ; $27f9
    !pet "You're not at the cottage."
    !byte $00
txt_2814:    ; $2814
    !pet "There is no bedroom here."
    !byte $00
txt_282e:    ; $282e
    !pet "I don't see anything unusual."
    !byte $00
txt_284c:    ; $284c
    !pet "I don't see that."
    !byte $00
txt_285e:    ; $285e
    !pet "EXAMINE "
    !byte $00
txt_2867:    ; $2867
    !pet "You're not at the church."
    !byte $00
txt_2881:    ; $2881
    !pet "You're not at the lighthouse."
    !byte $00
txt_289f:    ; $289f
    !pet "You're not at the church."
    !byte $00
txt_28b9:    ; $28b9
    !pet "There is no well here."
    !byte $00
txt_28d0:    ; $28d0
    !pet "There's no rope here."
    !byte $00
txt_28e6:    ; $28e6
    !pet "You can't go that way."
    !byte $00
txt_28fd:    ; $28fd
    !pet "You are carrying:"
    !byte $00
txt_290f:    ; $290f
    !pet "  - key"
    !byte $00
txt_2917:    ; $2917
    !pet "  - lamp"
    !byte $00
txt_2920:    ; $2920
    !pet "  - handle"
    !byte $00
txt_292b:    ; $292b
    !pet "  - medallion"
    !byte $00
txt_2939:    ; $2939
    !pet "  - hammer"
    !byte $00
txt_2944:    ; $2944
    !pet "  - crystal"
    !byte $00
txt_2950:    ; $2950
    !pet "  - log"
    !byte $00
txt_2958:    ; $2958
    !pet "  - oil"
    !byte $00
txt_2960:    ; $2960
    !pet "Nothing."
    !byte $00
txt_2969:    ; $2969
    !pet "I don't understand."
    !byte $00
txt_297d:    ; $297d
    !byte $12
    !pet "Lighthouse Steps"
    !byte $92,$0d,$00
txt_2991:    ; $2991
    !pet "Jagged rocks rise from the black water,"
    !byte $00
txt_29b9:    ; $29b9
    !pet "slick with salt and seaweed. Carved    "
    !byte $00
txt_29e1:    ; $29e1
    !pet "into the stone, a narrow flight of     "
    !byte $00
txt_2a09:    ; $2a09
    !pet "steps climbs toward the lighthouse     "
    !byte $00
txt_2a31:    ; $2a31
    !pet "above.                                 "
    !byte $00
txt_2a59:    ; $2a59
    !pet "Each step is worn smooth by decades of "
    !byte $00
txt_2a81:    ; $2a81
    !pet "wind, rain, and lonely footsteps.      "
    !byte $00
txt_2aa9:    ; $2aa9
    !pet "key"
    !byte $00
txt_2aad:    ; $2aad
    !pet "lamp"
    !byte $00
txt_2ab2:    ; $2ab2
    !pet "handle"
    !byte $00
txt_2ab9:    ; $2ab9
    !pet "medallion"
    !byte $00
txt_2ac3:    ; $2ac3
    !pet "hammer"
    !byte $00
txt_2aca:    ; $2aca
    !pet "crystal"
    !byte $00
txt_2ad2:    ; $2ad2
    !pet "log"
    !byte $00
txt_2ad6:    ; $2ad6
    !pet "oil"
    !byte $00
txt_2ada:    ; $2ada
    !pet "Items: "
    !byte $00

room_00_lighthouse_steps:    ; $2ae2
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_297d                  ; Lighthouse Steps
    LDY #>txt_297d
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_2991                  ; Jagged rocks rise from the black water,
    LDY #>txt_2991
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_29b9                  ; slick with salt and seaweed. Carved
    LDY #>txt_29b9
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_29e1                  ; into the stone, a narrow flight of
    LDY #>txt_29e1
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_2a09                  ; steps climbs toward the lighthouse
    LDY #>txt_2a09
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_2a31                  ; above.
    LDY #>txt_2a31
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_2a59                  ; Each step is worn smooth by decades of
    LDY #>txt_2a59
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_2a81                  ; wind, rain, and lonely footsteps.
    LDY #>txt_2a81
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #$00
    JSR list_items
    RTS
txt_2b65:    ; $2b65
    !byte $12
    !pet "Lighthouse Outside Door"
    !byte $92,$0d,$00
txt_2b80:    ; $2b80
    !pet "Before you stands a weathered lighthouse"
    !byte $00
txt_2ba9:    ; $2ba9
    !pet "door, its heavy wood scarred by years of"
    !byte $00
txt_2bd2:    ; $2bd2
    !pet "salt spray and storms. Brass fittings   "
    !byte $00
txt_2bfb:    ; $2bfb
    !pet "gleams dully in the dim light, and the  "
    !byte $00
txt_2c24:    ; $2c24
    !pet "keyhole stares back like a dark eye.    "
    !byte $00
txt_2c4d:    ; $2c4d
    !pet "Behind you, the steps descend to the    "
    !byte $00
txt_2c76:    ; $2c76
    !pet "rocky shore below.                      "
    !byte $00
txt_2c9f:    ; $2c9f
    !pet "key"
    !byte $00
txt_2ca3:    ; $2ca3
    !pet "lamp"
    !byte $00
txt_2ca8:    ; $2ca8
    !pet "handle"
    !byte $00
txt_2caf:    ; $2caf
    !pet "medallion"
    !byte $00
txt_2cb9:    ; $2cb9
    !pet "hammer"
    !byte $00
txt_2cc0:    ; $2cc0
    !pet "crystal"
    !byte $00
txt_2cc8:    ; $2cc8
    !pet "log"
    !byte $00
txt_2ccc:    ; $2ccc
    !pet "oil"
    !byte $00
txt_2cd0:    ; $2cd0
    !pet "Items: "
    !byte $00

room_04_lighthouse_outside_door:    ; $2cd8
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_2b65                  ; Lighthouse Outside Door
    LDY #>txt_2b65
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_2b80                  ; Before you stands a weathered lighthouse
    LDY #>txt_2b80
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2ba9                  ; door, its heavy wood scarred by years of
    LDY #>txt_2ba9
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2bd2                  ; salt spray and storms. Brass fittings
    LDY #>txt_2bd2
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2bfb                  ; gleams dully in the dim light, and the
    LDY #>txt_2bfb
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2c24                  ; keyhole stares back like a dark eye.
    LDY #>txt_2c24
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2c4d                  ; Behind you, the steps descend to the
    LDY #>txt_2c4d
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2c76                  ; rocky shore below.
    LDY #>txt_2c76
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$04
    JSR list_items
    RTS
txt_2d5b:    ; $2d5b
    !byte $12
    !pet "Lighthouse Ground Floor"
    !byte $92,$0d,$00
txt_2d76:    ; $2d76
    !pet "You stand inside the lighthouse. A      "
    !byte $00
txt_2d9f:    ; $2d9f
    !pet "spiral staircase winds upward into the  "
    !byte $00
txt_2dc8:    ; $2dc8
    !pet "darkness above. A heavy wooden door     "
    !byte $00
txt_2df1:    ; $2df1
    !pet "stands closed behind you, and a small   "
    !byte $00
txt_2e1a:    ; $2e1a
    !pet "window lets in dim light from outside.  "
    !byte $00
txt_2e43:    ; $2e43
    !pet "The air is still and heavy with dust.   "
    !byte $00
txt_2e6c:    ; $2e6c
    !pet "                                        "
    !byte $00
txt_2e95:    ; $2e95
    !pet "key"
    !byte $00
txt_2e99:    ; $2e99
    !pet "lamp"
    !byte $00
txt_2e9e:    ; $2e9e
    !pet "handle"
    !byte $00
txt_2ea5:    ; $2ea5
    !pet "medallion"
    !byte $00
txt_2eaf:    ; $2eaf
    !pet "hammer"
    !byte $00
txt_2eb6:    ; $2eb6
    !pet "crystal"
    !byte $00
txt_2ebe:    ; $2ebe
    !pet "log"
    !byte $00
txt_2ec2:    ; $2ec2
    !pet "oil"
    !byte $00
txt_2ec6:    ; $2ec6
    !pet "Items: "
    !byte $00

room_05_lighthouse_ground_floor:    ; $2ece
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_2d5b                  ; Lighthouse Ground Floor
    LDY #>txt_2d5b
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_2d76                  ; You stand inside the lighthouse. A
    LDY #>txt_2d76
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2d9f                  ; spiral staircase winds upward into the
    LDY #>txt_2d9f
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2dc8                  ; darkness above. A heavy wooden door
    LDY #>txt_2dc8
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2df1                  ; stands closed behind you, and a small
    LDY #>txt_2df1
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2e1a                  ; window lets in dim light from outside.
    LDY #>txt_2e1a
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2e43                  ; The air is still and heavy with dust.
    LDY #>txt_2e43
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2e6c
    LDY #>txt_2e6c
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$05
    JSR list_items
    RTS
txt_2f51:    ; $2f51
    !byte $12
    !pet "Lighthouse Bedroom"
    !byte $92,$0d,$00
txt_2f67:    ; $2f67
    !pet "You are in the bedroom of the lighthouse."
    !byte $00
txt_2f91:    ; $2f91
    !pet "A simple bed sits against the wall,its "
    !byte $00
txt_2fb9:    ; $2fb9
    !pet "linens faded and worn. A small window   "
    !byte $00
txt_2fe2:    ; $2fe2
    !pet "overlooks the sea below. The spiral     "
    !byte $00
txt_300b:    ; $300b
    !pet "staircase continues both up and down.   "
    !byte $00
txt_3034:    ; $3034
    !pet "The room feels abandoned yet lived in.  "
    !byte $00
txt_305d:    ; $305d
    !pet "                                        "
    !byte $00
txt_3086:    ; $3086
    !pet "key"
    !byte $00
txt_308a:    ; $308a
    !pet "lamp"
    !byte $00
txt_308f:    ; $308f
    !pet "handle"
    !byte $00
txt_3096:    ; $3096
    !pet "medallion"
    !byte $00
txt_30a0:    ; $30a0
    !pet "hammer"
    !byte $00
txt_30a7:    ; $30a7
    !pet "crystal"
    !byte $00
txt_30af:    ; $30af
    !pet "log"
    !byte $00
txt_30b3:    ; $30b3
    !pet "oil"
    !byte $00
txt_30b7:    ; $30b7
    !pet "Items: "
    !byte $00

room_06_lighthouse_bedroom:    ; $30bf
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_2f51                  ; Lighthouse Bedroom
    LDY #>txt_2f51
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_2f67                  ; You are in the bedroom of the lighthouse.
    LDY #>txt_2f67
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2f91                  ; A simple bed sits against the wall,its
    LDY #>txt_2f91
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2fb9                  ; linens faded and worn. A small window
    LDY #>txt_2fb9
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_2fe2                  ; overlooks the sea below. The spiral
    LDY #>txt_2fe2
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_300b                  ; staircase continues both up and down.
    LDY #>txt_300b
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3034                  ; The room feels abandoned yet lived in.
    LDY #>txt_3034
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_305d
    LDY #>txt_305d
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$06
    JSR list_items
    RTS
txt_3142:    ; $3142
    !byte $12
    !pet "Lighthouse Living Room"
    !byte $92,$0d,$00
txt_315c:    ; $315c
    !pet "You are in the living room of the       "
    !byte $00
txt_3185:    ; $3185
    !pet "lighthouse. A comfortable chair sits    "
    !byte $00
txt_31ae:    ; $31ae
    !pet "near a sturdy wooden table. An old      "
    !byte $00
txt_31d7:    ; $31d7
    !pet "stove stands against the wall, its      "
    !byte $00
txt_3200:    ; $3200
    !pet "iron surface cold to the touch. The     "
    !byte $00
txt_3229:    ; $3229
    !pet "spiral staircase continues both up and  "
    !byte $00
txt_3252:    ; $3252
    !pet "down.                                   "
    !byte $00
txt_327b:    ; $327b
    !pet "key"
    !byte $00
txt_327f:    ; $327f
    !pet "lamp"
    !byte $00
txt_3284:    ; $3284
    !pet "handle"
    !byte $00
txt_328b:    ; $328b
    !pet "medallion"
    !byte $00
txt_3295:    ; $3295
    !pet "hammer"
    !byte $00
txt_329c:    ; $329c
    !pet "crystal"
    !byte $00
txt_32a4:    ; $32a4
    !pet "log"
    !byte $00
txt_32a8:    ; $32a8
    !pet "oil"
    !byte $00
txt_32ac:    ; $32ac
    !pet "chair"
    !byte $00
txt_32b2:    ; $32b2
    !pet "table"
    !byte $00
txt_32b8:    ; $32b8
    !pet "stove"
    !byte $00
txt_32be:    ; $32be
    !pet "Items: "
    !byte $00

room_07_lighthouse_living_room:    ; $32c6
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_3142                  ; Lighthouse Living Room
    LDY #>txt_3142
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_315c                  ; You are in the living room of the
    LDY #>txt_315c
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3185                  ; lighthouse. A comfortable chair sits
    LDY #>txt_3185
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_31ae                  ; near a sturdy wooden table. An old
    LDY #>txt_31ae
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_31d7                  ; stove stands against the wall, its
    LDY #>txt_31d7
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3200                  ; iron surface cold to the touch. The
    LDY #>txt_3200
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3229                  ; spiral staircase continues both up and
    LDY #>txt_3229
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3252                  ; down.
    LDY #>txt_3252
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$07
    JSR list_items
    RTS
txt_3349:    ; $3349
    !byte $12
    !pet "Lighthouse Top"
    !byte $92,$0d,$00
txt_335b:    ; $335b
    !pet "You emerge onto the top of the          "
    !byte $00
txt_3384:    ; $3384
    !pet "lighthouse. The wind whips around you,  "
    !byte $00
txt_33ad:    ; $33ad
    !pet "carrying the salty scent of the sea. A  "
    !byte $00
txt_33d6:    ; $33d6
    !pet "metal railing encircles the platform,   "
    !byte $00
txt_33ff:    ; $33ff
    !pet "weathered and rusted from years of      "
    !byte $00
txt_3428:    ; $3428
    !pet "exposure. The view stretches endlessly  "
    !byte $00
txt_3451:    ; $3451
    !pet "ocean to the horizon and rocky cliffs   "
    !byte $00
txt_347a:    ; $347a
    !pet "below. The spiral staircase descends    "
    !byte $00
txt_34a3:    ; $34a3
    !pet "back into the tower.                    "
    !byte $00
txt_34cc:    ; $34cc
    !pet "key"
    !byte $00
txt_34d0:    ; $34d0
    !pet "lamp"
    !byte $00
txt_34d5:    ; $34d5
    !pet "handle"
    !byte $00
txt_34dc:    ; $34dc
    !pet "medallion"
    !byte $00
txt_34e6:    ; $34e6
    !pet "hammer"
    !byte $00
txt_34ed:    ; $34ed
    !pet "crystal"
    !byte $00
txt_34f5:    ; $34f5
    !pet "log"
    !byte $00
txt_34f9:    ; $34f9
    !pet "oil"
    !byte $00
txt_34fd:    ; $34fd
    !pet "Items: "
    !byte $00

room_08_lighthouse_top:    ; $3505
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_3349                  ; Lighthouse Top
    LDY #>txt_3349
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_335b                  ; You emerge onto the top of the
    LDY #>txt_335b
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3384                  ; lighthouse. The wind whips around you,
    LDY #>txt_3384
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_33ad                  ; carrying the salty scent of the sea. A
    LDY #>txt_33ad
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_33d6                  ; metal railing encircles the platform,
    LDY #>txt_33d6
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_33ff                  ; weathered and rusted from years of
    LDY #>txt_33ff
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3428                  ; exposure. The view stretches endlessly
    LDY #>txt_3428
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3451                  ; ocean to the horizon and rocky cliffs
    LDY #>txt_3451
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_347a                  ; below. The spiral staircase descends
    LDY #>txt_347a
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_34a3                  ; back into the tower.
    LDY #>txt_34a3
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$08
    JSR list_items
    RTS
txt_35a0:    ; $35a0
    !byte $12
    !pet "The Pier"
    !byte $92,$0d,$00
txt_35ac:    ; $35ac
    !pet "You stand on the pier looking out to sea"
    !byte $00
txt_35d5:    ; $35d5
    !pet "and the previous Lighthouse keeper is   "
    !byte $00
txt_35fe:    ; $35fe
    !pet "returning to the mainland. The small    "
    !byte $00
txt_3627:    ; $3627
    !pet "boat grows smaller as it disappears into"
    !byte $00
txt_3650:    ; $3650
    !pet "the mist. Waves crash against the wooden"
    !byte $00
txt_3679:    ; $3679
    !pet "pilings beneath your feet, and the salt "
    !byte $00
txt_36a2:    ; $36a2
    !pet "air fills your lungs with each breath.  "
    !byte $00
txt_36cb:    ; $36cb
    !pet "You look out to sea from the weathered  "
    !byte $00
txt_36f4:    ; $36f4
    !pet "pier. The endless expanse of water      "
    !byte $00
txt_371d:    ; $371d
    !pet "stretches before you, its surface       "
    !byte $00
txt_3746:    ; $3746
    !pet "churned by wind and tide. Seagulls      "
    !byte $00
txt_376f:    ; $376f
    !pet "circle overhead, their cries carried    "
    !byte $00
txt_3798:    ; $3798
    !pet "away by the breeze. The lighthouse      "
    !byte $00
txt_37c1:    ; $37c1
    !pet "stands tall behind you.                 "
    !byte $00
txt_37ea:    ; $37ea
    !pet "key"
    !byte $00
txt_37ee:    ; $37ee
    !pet "lamp"
    !byte $00
txt_37f3:    ; $37f3
    !pet "handle"
    !byte $00
txt_37fa:    ; $37fa
    !pet "medallion"
    !byte $00
txt_3804:    ; $3804
    !pet "hammer"
    !byte $00
txt_380b:    ; $380b
    !pet "crystal"
    !byte $00
txt_3813:    ; $3813
    !pet "log"
    !byte $00
txt_3817:    ; $3817
    !pet "oil"
    !byte $00
txt_381b:    ; $381b
    !pet "Items: "
    !byte $00
txt_3823:    ; $3823
    !pet "Waves crash against the wooden pilings"
    !byte $00
txt_384a:    ; $384a
    !pet "The wooden pier extends out over the sea."
    !byte $00
txt_3874:    ; $3874
    !pet "The small boat disappears into the mist."
    !byte $00
txt_389d:    ; $389d
    !pet "The endless sea stretches into the mist."
    !byte $00
txt_38c6:    ; $38c6
    !pet "The water's surface churns with wind."
    !byte $00
txt_38ec:    ; $38ec
    !pet "Seagulls circle overhead, crying."
    !byte $00
txt_390e:    ; $390e
    !pet "The lighthouse stands tall behind you."
    !byte $00
txt_3935:    ; $3935
    !pet "The boat has long since disappeared."
    !byte $00
txt_395a:    ; $395a
    !pet "You can't do that."
    !byte $00

room_09_the_pier:    ; $396d
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_35a0                  ; The Pier
    LDY #>txt_35a0
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA pier_seen
    BEQ L39f2
    LDA #<txt_36cb                  ; You look out to sea from the weathered
    LDY #>txt_36cb
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_36f4                  ; pier. The endless expanse of water
    LDY #>txt_36f4
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_371d                  ; stretches before you, its surface
    LDY #>txt_371d
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3746                  ; churned by wind and tide. Seagulls
    LDY #>txt_3746
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_376f                  ; circle overhead, their cries carried
    LDY #>txt_376f
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3798                  ; away by the breeze. The lighthouse
    LDY #>txt_3798
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_37c1                  ; stands tall behind you.
    LDY #>txt_37c1
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    JMP L3a4b
L39f2:    ; $39f2
    LDA #<txt_35ac                  ; You stand on the pier looking out to sea
    LDY #>txt_35ac
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_35d5                  ; and the previous Lighthouse keeper is
    LDY #>txt_35d5
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_35fe                  ; returning to the mainland. The small
    LDY #>txt_35fe
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3627                  ; boat grows smaller as it disappears into
    LDY #>txt_3627
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3650                  ; the mist. Waves crash against the wooden
    LDY #>txt_3650
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_3679                  ; pilings beneath your feet, and the salt
    LDY #>txt_3679
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_36a2                  ; air fills your lungs with each breath.
    LDY #>txt_36a2
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$01
    STA pier_seen
L3a4b:    ; $3a4b
    LDA #$09
    JSR list_items
    RTS

check_pier:    ; $3a51
    LDA current_room
    CMP #$09
    BNE L3a59
    RTS
L3a59:    ; $3a59
    JSR unknown_command
    RTS
pier_messages:    ; $3a5d
    !word txt_3823
    !word $0000
    !word txt_384a
    !word txt_384a
    !word txt_3874
    !word txt_3935
    !word txt_389d
    !word txt_389d
    !word $0000
    !word txt_38c6
    !word $0000
    !word txt_38ec
    !word $0000
    !word txt_390e
    LDA #$00
    JMP choose_pier_message

cmd_examine_pier:    ; $3a7e
    LDA #$01
    JMP choose_pier_message
    LDA #$02
    JMP choose_pier_message
    LDA #$03
    JMP choose_pier_message
    LDA #$04
    JMP choose_pier_message

cmd_examine_seagulls:    ; $3a92
    LDA #$05
    JMP choose_pier_message
    LDA #$06
    JMP choose_pier_message

choose_pier_message:    ; $3a9c
    STA $02
    JSR check_pier
    LDA $02
    ASL A
    ASL A
    TAX
    LDA pier_seen
    BEQ L3ac1
    LDA pier_messages+2,X
    STA $fb
    LDA pier_messages+3,X
    STA $fc
    ORA $fb
    BEQ L3ad7
    LDA $fb
    LDY $fc
    JSR print_message
    RTS
L3ac1:    ; $3ac1
    LDA pier_messages,X
    STA $fb
    LDA pier_messages+1,X
    STA $fc
    ORA $fb
    BEQ L3ad7
    LDA $fb
    LDY $fc
    JSR print_message
    RTS
L3ad7:    ; $3ad7
    JSR unknown_command
    RTS

cannot_take_scenery:    ; $3adb
    JSR check_pier
    LDA #<txt_395a                  ; You can't do that.
    LDY #>txt_395a
    JSR print_message
    RTS

examine_here:    ; $3ae6
    LDA current_room
    CMP $02
    BNE L3af5
    LDA $fb
    LDY $fc
    JSR print_message
    RTS
L3af5:    ; $3af5
    JSR unknown_command
    RTS

examine_three_rooms:    ; $3af9
    LDA current_room
    CMP $02
    BEQ L3b1e
    LDA $03
    CMP #$ff
    BEQ L3b1a
    LDA current_room
    CMP $03
    BEQ L3b1e
    LDA $04
    CMP #$ff
    BEQ L3b1a
    LDA current_room
    CMP $04
    BEQ L3b1e
L3b1a:    ; $3b1a
    JSR unknown_command
    RTS
L3b1e:    ; $3b1e
    LDA $fb
    LDY $fc
    JSR print_message
    RTS
txt_3b26:    ; $3b26
    !pet "Jagged rocks rise from the black water."
    !byte $00
txt_3b4e:    ; $3b4e
    !pet "Worn steps climb toward the lighthouse."
    !byte $00
txt_3b76:    ; $3b76
    !pet "Black water, slick with salt and        seaweed."
    !byte $00

cmd_examine_rocks:    ; $3ba7
    LDA #$00
    STA $02
    LDA #<txt_3b26                  ; Jagged rocks rise from the black water.
    STA $fb
    LDA #>txt_3b26
    STA $fc
    LDA current_room
    CMP #$00
    BEQ L3bca
    CMP #$0c
    BEQ L3bd2
    CMP #$1d
    BEQ L3bda
    CMP #$17
    BEQ L3be2
    JSR unknown_command
    RTS
L3bca:    ; $3bca
    LDA #<txt_3b26                  ; Jagged rocks rise from the black water.
    LDY #>txt_3b26
    JSR print_message
    RTS
L3bd2:    ; $3bd2
    LDA #<txt_3bf7                  ; Rocky cliffs rise like ancient guardians.
    LDY #>txt_3bf7
    JSR print_message
    RTS
L3bda:    ; $3bda
    LDA #<txt_3c2a                  ; Waves crash around the rocks at the cliff base.
    LDY #>txt_3c2a
    JSR print_message
    RTS
L3be2:    ; $3be2
    LDA rock_broken
    BNE L3bef
    LDA #<txt_3c5e                  ; One vein in the wall holds a faint glint deeper in.
    LDY #>txt_3c5e
    JSR print_message
    RTS
L3bef:    ; $3bef
    LDA #<txt_3c96                  ; Smashed stone; a hole gapes where you struck.
    LDY #>txt_3c96
    JSR print_message
    RTS
txt_3bf7:    ; $3bf7
    !pet "Rocky cliffs rise like ancient          guardians."
    !byte $00
txt_3c2a:    ; $3c2a
    !pet "Waves crash around the rocks at the     cliff base."
    !byte $00
txt_3c5e:    ; $3c5e
    !pet "One vein in the wall holds a faint     glint deeper in."
    !byte $00
txt_3c96:    ; $3c96
    !pet "Smashed stone; a hole gapes where you  struck."
    !byte $00

cmd_examine_steps:    ; $3cc5
    LDA current_room
    CMP #$00
    BEQ L3cdc
    CMP #$04
    BEQ L3ce4
    CMP #$19
    BEQ L3cec
    CMP #$21
    BEQ L3cf4
    JSR unknown_command
    RTS
L3cdc:    ; $3cdc
    LDA #<txt_3b4e                  ; Worn steps climb toward the lighthouse.
    LDY #>txt_3b4e
    JSR print_message
    RTS
L3ce4:    ; $3ce4
    LDA #<txt_3cfc                  ; The steps descend to the rocky shore below.
    LDY #>txt_3cfc
    JSR print_message
    RTS
L3cec:    ; $3cec
    LDA #<txt_3d2b                  ; Steps lead up into the tower above.
    LDY #>txt_3d2b
    JSR print_message
    RTS
L3cf4:    ; $3cf4
    LDA #<txt_3d4f                  ; The steps lead back down into the church below.
    LDY #>txt_3d4f
    JSR print_message
    RTS
txt_3cfc:    ; $3cfc
    !pet "The steps descend to the rocky shore    below."
    !byte $00
txt_3d2b:    ; $3d2b
    !pet "Steps lead up into the tower above."
    !byte $00
txt_3d4f:    ; $3d4f
    !pet "The steps lead back down into the church below."
    !byte $00

old_examine_water:    ; $3d7f
    LDA #$00
    STA $02
    LDA #<txt_3b76                  ; Black water, slick with salt and seaweed.
    STA $fb
    LDA #>txt_3b76
    STA $fc
    JMP examine_here
txt_3d8e:    ; $3d8e
    !pet "A weathered lighthouse door, scarred by storms."
    !byte $00
txt_3dbe:    ; $3dbe
    !pet "The brass handle gleams dully in the dim light."
    !byte $00
txt_3dee:    ; $3dee
    !pet "A square spindle where a winding handle should fit."
    !byte $00
txt_3e22:    ; $3e22
    !pet "A wooden winding handle, rough and      salt-stained. It fits something square."
    !byte $00
txt_3e72:    ; $3e72
    !pet "The keyhole stares back like a dark eye."
    !byte $00

cmd_examine_door:    ; $3e9b
    LDA current_room
    CMP #$04
    BEQ L3eba
    CMP #$05
    BEQ L3ec2
    CMP #$0d
    BEQ L3eca
    CMP #$1b
    BEQ L3ed2
    CMP #$1f
    BEQ L3eda
    CMP #$20
    BEQ L3ee2
    JSR unknown_command
    RTS
L3eba:    ; $3eba
    LDA #<txt_3d8e                  ; A weathered lighthouse door, scarred by storms.
    LDY #>txt_3d8e
    JSR print_message
    RTS
L3ec2:    ; $3ec2
    LDA #<txt_3eea                  ; A heavy wooden door stands closed.
    LDY #>txt_3eea
    JSR print_message
    RTS
L3eca:    ; $3eca
    LDA #<txt_3f0d                  ; A simple wooden door, worn smooth by countless hands.
    LDY #>txt_3f0d
    JSR print_message
    RTS
L3ed2:    ; $3ed2
    LDA #<txt_3f46                  ; The door is missing - only a dark opening remains.
    LDY #>txt_3f46
    JSR print_message
    RTS
L3eda:    ; $3eda
    LDA #<txt_3f7f                  ; A door leads to the bedroom and one back outside.
    LDY #>txt_3f7f
    JSR print_message
    RTS
L3ee2:    ; $3ee2
    LDA #<txt_3fb1                  ; A door leads back to the living room.
    LDY #>txt_3fb1
    JSR print_message
    RTS
txt_3eea:    ; $3eea
    !pet "A heavy wooden door stands closed."
    !byte $00
txt_3f0d:    ; $3f0d
    !pet "A simple wooden door, worn smooth by    countless hands."
    !byte $00
txt_3f46:    ; $3f46
    !pet "The door is missing - only a dark       opening remains."
    !byte $00
txt_3f7f:    ; $3f7f
    !pet "A door leads to the bedroom and one back outside."
    !byte $00
txt_3fb1:    ; $3fb1
    !pet "A door leads back to the living room."
    !byte $00

cmd_examine_handle:    ; $3fd7
    LDA handle_pos
    CMP #$ff
    BEQ L3fed
    LDA current_room
    CMP #$04
    BEQ L3ff5
    CMP #$1e
    BEQ L3ffd
    JSR unknown_command
    RTS
L3fed:    ; $3fed
    LDA #<txt_3e22                  ; A wooden winding handle, rough and salt-stained. It fits something square.
    LDY #>txt_3e22
    JSR print_message
    RTS
L3ff5:    ; $3ff5
    LDA #<txt_3dbe                  ; The brass handle gleams dully in the dim light.
    LDY #>txt_3dbe
    JSR print_message
    RTS
L3ffd:    ; $3ffd
    LDA #<txt_3dee                  ; A square spindle where a winding handle should fit.
    LDY #>txt_3dee
    JSR print_message
    RTS

cmd_examine_keyhole:    ; $4005
    LDA #$04
    STA $02
    LDA #<txt_3e72                  ; The keyhole stares back like a dark eye.
    STA $fb
    LDA #>txt_3e72
    STA $fc
    JMP examine_here
txt_4014:    ; $4014
    !pet "A spiral staircase winds upward into    darkness."
    !byte $00
txt_4046:    ; $4046
    !pet "A small window lets in dim light from   outside."
    !byte $00

cmd_examine_staircase:    ; $4077
    LDA current_room
    CMP #$05
    BEQ L408e
    CMP #$06
    BEQ L408e
    CMP #$07
    BEQ L408e
    CMP #$08
    BEQ L4096
    JSR unknown_command
    RTS
L408e:    ; $408e
    LDA #<txt_4014                  ; A spiral staircase winds upward into darkness.
    LDY #>txt_4014
    JSR print_message
    RTS
L4096:    ; $4096
    LDA #<txt_409e                  ; The spiral staircase descends back into the tower.
    LDY #>txt_409e
    JSR print_message
    RTS
txt_409e:    ; $409e
    !pet "The spiral staircase descends back into the tower."
    !byte $00

cmd_examine_window:    ; $40d1
    LDA current_room
    CMP #$05
    BEQ L40e4
    CMP #$06
    BEQ L40ec
    CMP #$21
    BEQ L40f4
    JSR unknown_command
    RTS
L40e4:    ; $40e4
    LDA #<txt_4046                  ; A small window lets in dim light from outside.
    LDY #>txt_4046
    JSR print_message
    RTS
L40ec:    ; $40ec
    LDA #<txt_40fc                  ; A small window overlooks the sea below.
    LDY #>txt_40fc
    JSR print_message
    RTS
L40f4:    ; $40f4
    LDA #<txt_4124                  ; Narrow windows let faint light filter through.
    LDY #>txt_4124
    JSR print_message
    RTS
txt_40fc:    ; $40fc
    !pet "A small window overlooks the sea below."
    !byte $00
txt_4124:    ; $4124
    !pet "Narrow windows let faint light filter   through."
    !byte $00
txt_4155:    ; $4155
    !pet "A simple bed, its linens faded and worn."
    !byte $00

cmd_examine_bed:    ; $417e
    LDA current_room
    CMP #$06
    BEQ L418d
    CMP #$20
    BEQ L4195
    JSR unknown_command
    RTS
L418d:    ; $418d
    LDA #<txt_4155                  ; A simple bed, its linens faded and worn.
    LDY #>txt_4155
    JSR print_message
    RTS
L4195:    ; $4195
    LDA #<txt_419d                  ; A narrow bed, the blanket grey with dust.
    LDY #>txt_419d
    JSR print_message
    RTS
txt_419d:    ; $419d
    !pet "A narrow bed, the blanket grey with     dust."
    !byte $00
txt_41cb:    ; $41cb
    !pet "A comfortable chair sits near the table."
    !byte $00
txt_41f4:    ; $41f4
    !pet "A sturdy wooden table."
    !byte $00
txt_420b:    ; $420b
    !pet "An old stove, its iron surface cold to  the touch."
    !byte $00

cmd_examine_chair:    ; $423e
    LDA #$07
    STA $02
    LDA #<txt_41cb                  ; A comfortable chair sits near the table.
    STA $fb
    LDA #>txt_41cb
    STA $fc
    JMP examine_here

cmd_examine_table:    ; $424d
    LDA current_room
    CMP #$07
    BEQ L425c
    CMP #$1f
    BEQ L4264
    JSR unknown_command
    RTS
L425c:    ; $425c
    LDA #<txt_41f4                  ; A sturdy wooden table.
    LDY #>txt_41f4
    JSR print_message
    RTS
L4264:    ; $4264
    LDA #<txt_426c                  ; A table with one chair. Everything is dusty.
    LDY #>txt_426c
    JSR print_message
    RTS
txt_426c:    ; $426c
    !pet "A table with one chair. Everything is   dusty."
    !byte $00

cmd_examine_stove:    ; $429b
    LDA current_room
    CMP #$07
    BEQ L42aa
    CMP #$1f
    BEQ L42b2
    JSR unknown_command
    RTS
L42aa:    ; $42aa
    LDA #<txt_420b                  ; An old stove, its iron surface cold to the touch.
    LDY #>txt_420b
    JSR print_message
    RTS
L42b2:    ; $42b2
    LDA #<txt_42ba                  ; A small stove, cold and unused.
    LDY #>txt_42ba
    JSR print_message
    RTS
txt_42ba:    ; $42ba
    !pet "A small stove, cold and unused."
    !byte $00
txt_42da:    ; $42da
    !pet "A metal railing, weathered and rusted   from exposure."
    !byte $00
txt_4311:    ; $4311
    !pet "The view stretches to the ocean at the  horizon."
    !byte $00
txt_4342:    ; $4342
    !pet "Rocky cliffs and endless ocean spread   below."
    !byte $00

cmd_examine_railing:    ; $4371
    LDA #$08
    STA $02
    LDA #<txt_42da                  ; A metal railing, weathered and rusted from exposure.
    STA $fb
    LDA #>txt_42da
    STA $fc
    JMP examine_here

cmd_examine_sea:    ; $4380
    LDA current_room
    CMP #$09
    BEQ L4397
    CMP #$08
    BEQ L439f
    CMP #$1c
    BEQ L43a7
    CMP #$1d
    BEQ L43af
    JSR unknown_command
    RTS
L4397:    ; $4397
    LDA #<txt_389d                  ; The endless sea stretches into the mist.
    LDY #>txt_389d
    JSR print_message
    RTS
L439f:    ; $439f
    LDA #<txt_4311                  ; The view stretches to the ocean at the horizon.
    LDY #>txt_4311
    JSR print_message
    RTS
L43a7:    ; $43a7
    LDA #<txt_43b7                  ; The sea churns on the rocks far below.
    LDY #>txt_43b7
    JSR print_message
    RTS
L43af:    ; $43af
    LDA #<txt_43de                  ; Waves crash around you, soaking the stone.
    LDY #>txt_43de
    JSR print_message
    RTS
txt_43b7:    ; $43b7
    !pet "The sea churns on the rocks far below."
    !byte $00
txt_43de:    ; $43de
    !pet "Waves crash around you, soaking the     stone."
    !byte $00

cmd_examine_view:    ; $440d
    LDA current_room
    CMP #$08
    BEQ L441c
    CMP #$21
    BEQ L4424
    JSR unknown_command
    RTS
L441c:    ; $441c
    LDA #<txt_4342                  ; Rocky cliffs and endless ocean spread below.
    LDY #>txt_4342
    JSR print_message
    RTS
L4424:    ; $4424
    LDA #<txt_442c                  ; The island spreads below - trees, cottage, sea.
    LDY #>txt_442c
    JSR print_message
    RTS
txt_442c:    ; $442c
    !pet "The island spreads below - trees,       cottage, sea."
    !byte $00
txt_4462:    ; $4462
    !pet "Pale sand stretches wide beneath your   feet."
    !byte $00
txt_4490:    ; $4490
    !pet "Gentle waves whisper as they wash       ashore."
    !byte $00
txt_44c0:    ; $44c0
    !pet "A dark cave beckons from the rocky      cliffs."
    !byte $00

cmd_examine_water:    ; $44f0
    LDA current_room
    CMP #$09
    BNE L4508
    LDA pier_seen
    BEQ L4504
    LDA #<txt_38c6                  ; The water's surface churns with wind.
    LDY #>txt_38c6
    JSR print_message
    RTS
L4504:    ; $4504
    JSR unknown_command
    RTS
L4508:    ; $4508
    CMP #$00
    BEQ L4510
    JSR unknown_command
    RTS
L4510:    ; $4510
    LDA #<txt_3b76                  ; Black water, slick with salt and seaweed.
    LDY #>txt_3b76
    JSR print_message
    RTS

cmd_examine_sand:    ; $4518
    LDA #$0a
    STA $02
    LDA #<txt_4462                  ; Pale sand stretches wide beneath your feet.
    STA $fb
    LDA #>txt_4462
    STA $fc
    JMP examine_here

cmd_examine_waves:    ; $4527
    LDA current_room
    CMP #$09
    BNE L453f
    LDA pier_seen
    BNE L453b
    LDA #<txt_3823                  ; Waves crash against the wooden pilings
    LDY #>txt_3823
    JSR print_message
    RTS
L453b:    ; $453b
    JSR unknown_command
    RTS
L453f:    ; $453f
    CMP #$0a
    BEQ L454b
    CMP #$1d
    BEQ L4553
    JSR unknown_command
    RTS
L454b:    ; $454b
    LDA #<txt_4490                  ; Gentle waves whisper as they wash ashore.
    LDY #>txt_4490
    JSR print_message
    RTS
L4553:    ; $4553
    LDA #<txt_455b                  ; Waves crash around you at the cliff base.
    LDY #>txt_455b
    JSR print_message
    RTS
txt_455b:    ; $455b
    !pet "Waves crash around you at the cliff     base."
    !byte $00

cmd_examine_cave:    ; $4589
    LDA current_room
    CMP #$0a
    BEQ L45a0
    CMP #$0c
    BEQ L45a8
    CMP #$17
    BEQ L45b0
    CMP #$18
    BEQ L45b8
    JSR unknown_command
    RTS
L45a0:    ; $45a0
    LDA #<txt_44c0                  ; A dark cave beckons from the rocky cliffs.
    LDY #>txt_44c0
    JSR print_message
    RTS
L45a8:    ; $45a8
    LDA #<txt_45c0                  ; The opening yawns dark and mysterious.
    LDY #>txt_45c0
    JSR print_message
    RTS
L45b0:    ; $45b0
    LDA #<txt_45e7                  ; A hidden cave, ancient and full of secrets.
    LDY #>txt_45e7
    JSR print_message
    RTS

; Nel PRG questo puntatore coincide con il codice stesso. Mantenuto per fedeltà.
L45b8:    ; $45b8
    LDA #<L45b8
    LDY #>L45b8
    JSR print_message
    RTS
txt_45c0:    ; $45c0
    !pet "The opening yawns dark and mysterious."
    !byte $00
txt_45e7:    ; $45e7
    !pet "A hidden cave, ancient and full of      secrets."
    !byte $00
txt_4618:    ; $4618
    !pet "The passage continues deeper into       darkness."
    !byte $00
txt_464a:    ; $464a
    !pet "A narrow path winds through the verdant meadow."
    !byte $00
txt_467a:    ; $467a
    !pet "An old church stands in the distance."
    !byte $00
txt_46a0:    ; $46a0
    !pet "The lighthouse stands tall against the  sky."
    !byte $00

cmd_examine_path:    ; $46cd
    LDA current_room
    CMP #$0b
    BEQ L46e0
    CMP #$1b
    BEQ L46e8
    CMP #$1e
    BEQ L46f0
    JSR unknown_command
    RTS
L46e0:    ; $46e0
    LDA #<txt_464a                  ; A narrow path winds through the verdant meadow.
    LDY #>txt_464a
    JSR print_message
    RTS
L46e8:    ; $46e8
    LDA #<txt_46f8                  ; The path returns through the woods to the south.
    LDY #>txt_46f8
    JSR print_message
    RTS
L46f0:    ; $46f0
    LDA #<txt_472b                  ; The path leads north back to the church.
    LDY #>txt_472b
    JSR print_message
    RTS
txt_46f8:    ; $46f8
    !pet "The path returns through the woods to   the south."
    !byte $00
txt_472b:    ; $472b
    !pet "The path leads north back to the church."
    !byte $00

cmd_examine_church:    ; $4754
    LDA #$0b
    STA $02
    LDA #<txt_467a                  ; An old church stands in the distance.
    STA $fb
    LDA #>txt_467a
    STA $fc
    JMP examine_here

cmd_examine_lighthouse:    ; $4763
    LDA current_room
    CMP #$09
    BNE L477b
    LDA pier_seen
    BEQ L4777
    LDA #<txt_390e                  ; The lighthouse stands tall behind you.
    LDY #>txt_390e
    JSR print_message
    RTS
L4777:    ; $4777
    JSR unknown_command
    RTS
L477b:    ; $477b
    CMP #$00
    BEQ L47b3
    CMP #$04
    BEQ L47bb
    CMP #$05
    BEQ L479b
    CMP #$06
    BEQ L47a3
    CMP #$07
    BEQ L47ab
    CMP #$08
    BEQ L47cb
    CMP #$0b
    BEQ L47c3
    JSR unknown_command
    RTS
L479b:    ; $479b
    LDA #<txt_48a4                  ; You stand inside the lighthouse. Stone walls enclose you.
    LDY #>txt_48a4
    JSR print_message
    RTS
L47a3:    ; $47a3
    LDA #<txt_48df                  ; The lighthouse bedroom surrounds you - small and abandoned.
    LDY #>txt_48df
    JSR print_message
    RTS
L47ab:    ; $47ab
    LDA #<txt_491c                  ; You are in the lighthouse living quarters. Cozy but neglected.
    LDY #>txt_491c
    JSR print_message
    RTS
L47b3:    ; $47b3
    LDA #<txt_47fb                  ; The lighthouse towers above. From this distance you can see little more th
    LDY #>txt_47fb
    JSR print_message
    RTS
L47bb:    ; $47bb
    LDA #<txt_485b                  ; The lighthouse tower looms before you. The door is the focus from here.
    LDY #>txt_485b
    JSR print_message
    RTS
L47c3:    ; $47c3
    LDA #<txt_46a0                  ; The lighthouse stands tall against the sky.
    LDY #>txt_46a0
    JSR print_message
    RTS
L47cb:    ; $47cb
    LDA #<txt_47d3                  ; You stand at the top of the lighthouse.
    LDY #>txt_47d3
    JSR print_message
    RTS
txt_47d3:    ; $47d3
    !pet "You stand at the top of the lighthouse."
    !byte $00
txt_47fb:    ; $47fb
    !pet "The lighthouse towers above. From this  distance you can see little more than   its silhouette."
    !byte $00
txt_485b:    ; $485b
    !pet "The lighthouse tower looms before you.  The door is the focus from here."
    !byte $00
txt_48a4:    ; $48a4
    !pet "You stand inside the lighthouse. Stone  walls enclose you."
    !byte $00
txt_48df:    ; $48df
    !pet "The lighthouse bedroom surrounds you -  small and abandoned."
    !byte $00
txt_491c:    ; $491c
    !pet "You are in the lighthouse living        quarters. Cozy but neglected."
    !byte $00
txt_4962:    ; $4962
    !pet "Rocky cliffs rise like ancient          guardians."
    !byte $00
txt_4995:    ; $4995
    !pet "The cave opening yawns dark and         mysterious."
    !byte $00

cmd_examine_cliffs:    ; $49c9
    LDA current_room
    CMP #$0c
    BEQ L49dc
    CMP #$0a
    BEQ L49e4
    CMP #$1c
    BEQ L49ec
    JSR unknown_command
    RTS
L49dc:    ; $49dc
    LDA #<txt_4962                  ; Rocky cliffs rise like ancient guardians.
    LDY #>txt_4962
    JSR print_message
    RTS
L49e4:    ; $49e4
    LDA #<txt_49f4                  ; Rocky cliffs surround the beach.
    LDY #>txt_49f4
    JSR print_message
    RTS
L49ec:    ; $49ec
    LDA #<txt_4a15                  ; A high cliff drops to the sea far below.
    LDY #>txt_4a15
    JSR print_message
    RTS
txt_49f4:    ; $49f4
    !pet "Rocky cliffs surround the beach."
    !byte $00
txt_4a15:    ; $4a15
    !pet "A high cliff drops to the sea far below."
    !byte $00

cmd_examine_opening:    ; $4a3e
    LDA current_room
    CMP #$0c
    BEQ L4a51
    CMP #$1b
    BEQ L4a59
    CMP #$1e
    BEQ L4a61
    JSR unknown_command
    RTS
L4a51:    ; $4a51
    LDA #<txt_4995                  ; The cave opening yawns dark and mysterious.
    LDY #>txt_4995
    JSR print_message
    RTS
L4a59:    ; $4a59
    LDA #<txt_4a69                  ; A dark opening where the door used to be.
    LDY #>txt_4a69
    JSR print_message
    RTS
L4a61:    ; $4a61
    LDA #<txt_4a95                  ; The opening drops into darkness below.
    LDY #>txt_4a95
    JSR print_message
    RTS
txt_4a69:    ; $4a69
    !pet "A dark opening where the door used to   be."
    !byte $00
txt_4a95:    ; $4a95
    !pet "The opening drops into darkness below."
    !byte $00
txt_4abc:    ; $4abc
    !pet "Stone walls weathered by time and       elements."
    !byte $00
txt_4aee:    ; $4aee
    !pet "The rope is stiff, then gives. The bell rings; dust falls and parts shine."
    !byte $00

cmd_examine_walls:    ; $4b39
    LDA current_room
    CMP #$0d
    BEQ L4b50
    CMP #$17
    BEQ L4b58
    CMP #$18
    BEQ L4b60
    CMP #$1b
    BEQ L4b68
    JSR unknown_command
    RTS
L4b50:    ; $4b50
    LDA #<txt_4abc                  ; Stone walls weathered by time and elements.
    LDY #>txt_4abc
    JSR print_message
    RTS
L4b58:    ; $4b58
    LDA #<txt_4b70                  ; Strange markings cover the cave walls.
    LDY #>txt_4b70
    JSR print_message
    RTS
L4b60:    ; $4b60
    LDA #<txt_4b97                  ; Walls glow faintly with phosphorescent moss.
    LDY #>txt_4b97
    JSR print_message
    RTS
L4b68:    ; $4b68
    LDA #<txt_4bc5                  ; Stone walls, weathered; the roof sags.
    LDY #>txt_4bc5
    JSR print_message
    RTS
txt_4b70:    ; $4b70
    !pet "Strange markings cover the cave walls."
    !byte $00
txt_4b97:    ; $4b97
    !pet "Walls glow faintly with phosphorescent  moss."
    !byte $00
txt_4bc5:    ; $4bc5
    !pet "Stone walls, weathered; the roof sags."
    !byte $00

bell_action:    ; $4bec
    LDA current_room
    CMP #$0d
    BEQ L4bfb
    CMP #$21
    BEQ L4c03
    JSR unknown_command
    RTS
L4bfb:    ; $4bfb
    LDA #<txt_4c26                  ; The bell tower rises silently above.
    LDY #>txt_4c26
    JSR print_message
    RTS
L4c03:    ; $4c03
    LDA bell_rung
    BNE L4c1e
    LDA #$01
    STA bell_rung
    LDA beam_aimed
    BEQ L4c1e
    LDA #$01
    STA won
    JSR show_victory_image
    JSR ending_at_bell
    RTS
L4c1e:    ; $4c1e
    LDA #<txt_4aee                  ; The rope is stiff, then gives. The bell rings; dust falls and parts shine.
    LDY #>txt_4aee
    JSR print_message
    RTS
txt_4c26:    ; $4c26
    !pet "The bell tower rises silently above."
    !byte $00
txt_4c4b:    ; $4c4b
    !pet "Strange markings carved by unknown      hands."
    !byte $00
txt_4c7a:    ; $4c7a
    !pet "The carvings seem to aim at the         shattered patch of wall."
    !byte $00
txt_4cbb:    ; $4cbb
    !pet "A passage leads deeper into darkness."
    !byte $00

cmd_examine_markings:    ; $4ce1
    LDA current_room
    CMP #$17
    BNE L4cfd
    LDA rock_broken
    BEQ L4cf5
    LDA #<txt_4c7a                  ; The carvings seem to aim at the shattered patch of wall.
    LDY #>txt_4c7a
    JSR print_message
    RTS
L4cf5:    ; $4cf5
    LDA #<txt_4c4b                  ; Strange markings carved by unknown hands.
    LDY #>txt_4c4b
    JSR print_message
    RTS
L4cfd:    ; $4cfd
    JSR unknown_command
    RTS

cmd_examine_passage:    ; $4d01
    LDA current_room
    CMP #$17
    BEQ L4d10
    CMP #$18
    BEQ L4d18
    JSR unknown_command
    RTS
L4d10:    ; $4d10
    LDA #<txt_4cbb                  ; A passage leads deeper into darkness.
    LDY #>txt_4cbb
    JSR print_message
    RTS
L4d18:    ; $4d18
    LDA #<txt_4d20                  ; The passage continues deeper into the cave.
    LDY #>txt_4d20
    JSR print_message
    RTS
txt_4d20:    ; $4d20
    !pet "The passage continues deeper into the   cave."
    !byte $00
txt_4d4e:    ; $4d4e
    !pet "Cold stone underfoot, worn smooth."
    !byte $00
txt_4d71:    ; $4d71
    !pet "Rock chips crunch underfoot by the     wall."
    !byte $00

cmd_examine_floor:    ; $4d9e
    LDA current_room
    CMP #$17
    BNE L4dba
    LDA rock_broken
    BEQ L4db2
    LDA #<txt_4d71                  ; Rock chips crunch underfoot by the wall.
    LDY #>txt_4d71
    JSR print_message
    RTS
L4db2:    ; $4db2
    LDA #<txt_4d4e                  ; Cold stone underfoot, worn smooth.
    LDY #>txt_4d4e
    JSR print_message
    RTS
L4dba:    ; $4dba
    JSR unknown_command
    RTS
txt_4dbe:    ; $4dbe
    !pet "Phosphorescent moss glows faintly on the walls."
    !byte $00
txt_4dee:    ; $4dee
    !pet "Stalactites hang from the ceiling like  frozen tears."
    !byte $00

cmd_examine_moss:    ; $4e24
    LDA current_room
    CMP #$18
    BEQ L4e33
    CMP #$1a
    BEQ L4e3b
    JSR unknown_command
    RTS
L4e33:    ; $4e33
    LDA #<txt_4dbe                  ; Phosphorescent moss glows faintly on the walls.
    LDY #>txt_4dbe
    JSR print_message
    RTS
L4e3b:    ; $4e3b
    LDA #<txt_4e43                  ; Grey moss hangs from twisted branches.
    LDY #>txt_4e43
    JSR print_message
    RTS
txt_4e43:    ; $4e43
    !pet "Grey moss hangs from twisted branches."
    !byte $00

cmd_examine_stalactites:    ; $4e6a
    LDA #$18
    STA $02
    LDA #<txt_4dee                  ; Stalactites hang from the ceiling like frozen tears.
    STA $fb
    LDA #>txt_4dee
    STA $fc
    JMP examine_here
txt_4e79:    ; $4e79
    !pet "Wooden pews line the narrow aisle."
    !byte $00
txt_4e9c:    ; $4e9c
    !pet "The altar is stone. A shallow circular  recess suggests something fits here."
    !byte $00
txt_4ee9:    ; $4ee9
    !pet "A hidden compartment in the altar stands open."
    !byte $00
txt_4f18:    ; $4f18
    !pet "Stained glass casts dim light into the  church."
    !byte $00

cmd_examine_pews:    ; $4f48
    LDA #$19
    STA $02
    LDA #<txt_4e79                  ; Wooden pews line the narrow aisle.
    STA $fb
    LDA #>txt_4e79
    STA $fc
    JMP examine_here

cmd_examine_altar:    ; $4f57
    LDA current_room
    CMP #$19
    BNE L4f73
    LDA altar_open
    BEQ L4f6b
    LDA #<txt_4ee9                  ; A hidden compartment in the altar stands open.
    LDY #>txt_4ee9
    JSR print_message
    RTS
L4f6b:    ; $4f6b
    LDA #<txt_4e9c                  ; The altar is stone. A shallow circular recess suggests something fits here
    LDY #>txt_4e9c
    JSR print_message
    RTS
L4f73:    ; $4f73
    JSR unknown_command
    RTS

cmd_examine_glass:    ; $4f77
    LDA #$19
    STA $02
    LDA #<txt_4f18                  ; Stained glass casts dim light into the church.
    STA $fb
    LDA #>txt_4f18
    STA $fc
    JMP examine_here
txt_4f86:    ; $4f86
    !pet "Ancient trees crowd close, branches     twisted with moss."
    !byte $00

cmd_examine_trees:    ; $4fc1
    LDA #$1a
    STA $02
    LDA #<txt_4f86                  ; Ancient trees crowd close, branches twisted with moss.
    STA $fb
    LDA #>txt_4f86
    STA $fc
    JMP examine_here
txt_4fd0:    ; $4fd0
    !pet "A small, neglected cottage. Stone walls, sagging roof."
    !byte $00
txt_5007:    ; $5007
    !pet "The roof sags from years of neglect."
    !byte $00

cmd_examine_cottage:    ; $502c
    LDA #$1b
    STA $02
    LDA #<txt_4fd0                  ; A small, neglected cottage. Stone walls, sagging roof.
    STA $fb
    LDA #>txt_4fd0
    STA $fc
    JMP examine_here

cmd_examine_roof:    ; $503b
    LDA #$1b
    STA $02
    LDA #<txt_5007                  ; The roof sags from years of neglect.
    STA $fb
    LDA #>txt_5007
    STA $fc
    JMP examine_here
txt_504a:    ; $504a
    !pet "You stand at the edge of a high cliff."
    !byte $00
txt_5071:    ; $5071
    !pet "A rope is tied to a stake and drops over the edge."
    !byte $00
txt_50a4:    ; $50a4
    !pet "A stake secures the rope to the cliff."
    !byte $00

cmd_examine_cliff:    ; $50cb
    LDA #$1c
    STA $02
    LDA #<txt_504a                  ; You stand at the edge of a high cliff.
    STA $fb
    LDA #>txt_504a
    STA $fc
    JMP examine_here

cmd_examine_rope:    ; $50da
    LDA current_room
    CMP #$1c
    BEQ L50ed
    CMP #$21
    BEQ L50ed
    CMP #$1d
    BEQ L50f5
    JSR unknown_command
    RTS
L50ed:    ; $50ed
    LDA #<txt_5071                  ; A rope is tied to a stake and drops over the edge.
    LDY #>txt_5071
    JSR print_message
    RTS
L50f5:    ; $50f5
    LDA #<txt_50fd                  ; The rope dangles down from the cliff above.
    LDY #>txt_50fd
    JSR print_message
    RTS
txt_50fd:    ; $50fd
    !pet "The rope dangles down from the cliff    above."
    !byte $00

cmd_examine_stake:    ; $512c
    LDA #$1c
    STA $02
    LDA #<txt_50a4                  ; A stake secures the rope to the cliff.
    STA $fb
    LDA #>txt_50a4
    STA $fc
    JMP examine_here
txt_513b:    ; $513b
    !pet "A small boat smashed into the rocks -   timbers and rope tangled."
    !byte $00
txt_517d:    ; $517d
    !pet "Wedged in the wreckage, you spot a small oil can."
    !byte $00

cmd_examine_boat:    ; $51af
    LDA current_room
    CMP #$09
    BNE L51cb
    LDA pier_seen
    BEQ L51c3
    LDA #<txt_3935                  ; The boat has long since disappeared.
    LDY #>txt_3935
    JSR print_message
    RTS
L51c3:    ; $51c3
    LDA #<txt_3874                  ; The small boat disappears into the mist.
    LDY #>txt_3874
    JSR print_message
    RTS
L51cb:    ; $51cb
    CMP #$1d
    BEQ L51d3
    JSR unknown_command
    RTS
L51d3:    ; $51d3
    LDA #<txt_513b                  ; A small boat smashed into the rocks - timbers and rope tangled.
    LDY #>txt_513b
    JSR print_message
    LDA oil_used
    BNE L51f2
    LDA oil_pos
    CMP #$fe
    BNE L51f2
    LDA #$1d
    STA oil_pos
    LDA #<txt_517d                  ; Wedged in the wreckage, you spot a small oil can.
    LDY #>txt_517d
    JSR print_message
L51f2:    ; $51f2
    RTS
txt_51f3:    ; $51f3
    !pet "An old stone well. The opening drops    into darkness. The winding handle is    missing."
    !byte $00
txt_524c:    ; $524c
    !pet "The well mouth drips. The bucket was    hauled up recently."
    !byte $00
txt_5288:    ; $5288
    !pet "A wooden bucket hangs from a rusty hook."
    !byte $00
txt_52b1:    ; $52b1
    !pet "The bucket is damp. A medallion rests   inside."
    !byte $00
txt_52e1:    ; $52e1
    !pet "The curb is worn smooth by countless    hands."
    !byte $00

cmd_examine_well:    ; $5310
    LDA current_room
    CMP #$1e
    BNE L532c
    LDA bucket_raised
    BEQ L5324
    LDA #<txt_524c                  ; The well mouth drips. The bucket was hauled up recently.
    LDY #>txt_524c
    JSR print_message
    RTS
L5324:    ; $5324
    LDA #<txt_51f3                  ; An old stone well. The opening drops into darkness. The winding handle is 
    LDY #>txt_51f3
    JSR print_message
    RTS
L532c:    ; $532c
    JSR unknown_command
    RTS

cmd_examine_bucket:    ; $5330
    LDA current_room
    CMP #$1e
    BNE L534e
    LDA medallion_pos
    CMP #$1e
    BNE L5346
    LDA #<txt_52b1                  ; The bucket is damp. A medallion rests inside.
    LDY #>txt_52b1
    JSR print_message
    RTS
L5346:    ; $5346
    LDA #<txt_5288                  ; A wooden bucket hangs from a rusty hook.
    LDY #>txt_5288
    JSR print_message
    RTS
L534e:    ; $534e
    JSR unknown_command
    RTS

cmd_examine_curb:    ; $5352
    LDA #$1e
    STA $02
    LDA #<txt_52e1                  ; The curb is worn smooth by countless hands.
    STA $fb
    LDA #>txt_52e1
    STA $fc
    JMP examine_here
txt_5361:    ; $5361
    !pet "A cold fireplace, long unused."
    !byte $00

cmd_examine_fireplace:    ; $5380
    LDA #$1f
    STA $02
    LDA #<txt_5361                  ; A cold fireplace, long unused.
    STA $fb
    LDA #>txt_5361
    STA $fc
    JMP examine_here
txt_538f:    ; $538f
    !pet "A wooden wardrobe with a stuck door."
    !byte $00
txt_53b4:    ; $53b4
    !pet "A cracked mirror above a small          washstand."
    !byte $00

cmd_examine_wardrobe:    ; $53e7
    LDA #$20
    STA $02
    LDA #<txt_538f                  ; A wooden wardrobe with a stuck door.
    STA $fb
    LDA #>txt_538f
    STA $fc
    JMP examine_here

cmd_examine_mirror:    ; $53f6
    LDA #$20
    STA $02
    LDA #<txt_53b4                  ; A cracked mirror above a small washstand.
    STA $fb
    LDA #>txt_53b4
    STA $fc
    JMP examine_here
txt_5405:    ; $5405
    !pet "The rocky shore lies below, waves       against the rocks."
    !byte $00
txt_5440:    ; $5440
    !pet "Pale foam that fades like ghosts as the waves retreat."
    !byte $00
txt_5477:    ; $5477
    !pet "A verdant meadow stretches before you."
    !byte $00
txt_549e:    ; $549e
    !pet "Seaweed clings to the rocks, slick with salt."
    !byte $00
txt_54cc:    ; $54cc
    !pet "The wind whips around you, carrying the scent of the sea."
    !byte $00
txt_5506:    ; $5506
    !pet "The wind pulls at your clothes at the   cliff edge."
    !byte $00
txt_553a:    ; $553a
    !pet "The tower rises above, its bell silent  and still."
    !byte $00
txt_556d:    ; $556d
    !pet "You stand within the lighthouse tower."
    !byte $00
txt_5594:    ; $5594
    !pet "A metal platform encircled by the       railing."
    !byte $00
txt_55c5:    ; $55c5
    !pet "The air is still and heavy with dust."
    !byte $00
txt_55eb:    ; $55eb
    !pet "Cool air whispers from within the cave."
    !byte $00
txt_5613:    ; $5613
    !pet "The air is cool and damp."
    !byte $00
txt_562d:    ; $562d
    !pet "The air is cold and very still here."
    !byte $00
txt_5652:    ; $5652
    !pet "Dust hangs in the still air."
    !byte $00
txt_566f:    ; $566f
    !pet "Everything is dusty and long unused."
    !byte $00
txt_5694:    ; $5694
    !pet "Stalactites hang from the ceiling like  frozen tears."
    !byte $00
txt_56ca:    ; $56ca
    !pet "The sky stretches above, misty in the   distance."
    !byte $00
txt_56fc:    ; $56fc
    !pet "Stone carved by wind, rain and countless feet."
    !byte $00
txt_572b:    ; $572b
    !pet "Damp stone, secrets long forgotten."
    !byte $00
txt_574f:    ; $574f
    !pet "Waves soak the stone at the cliff base."
    !byte $00
txt_5777:    ; $5777
    !pet "Thick woodland, ancient trees crowding  close."
    !byte $00
txt_57a6:    ; $57a6
    !pet "Rock pools where timbers and rope lie   tangled."
    !byte $00
txt_57d7:    ; $57d7
    !pet "A rusty hook from which the bucket      hangs."
    !byte $00
txt_5806:    ; $5806
    !pet "Darkness swallows the light below."
    !byte $00
txt_5829:    ; $5829
    !pet "A blanket grey with dust, long unused."
    !byte $00
txt_5850:    ; $5850
    !pet "A small washstand beneath the cracked   mirror."
    !byte $00
txt_5880:    ; $5880
    !pet "A narrow aisle between the wooden pews."
    !byte $00
txt_58a8:    ; $58a8
    !pet "A doorway leads outside the church."
    !byte $00
txt_58cc:    ; $58cc
    !pet "The island spreads below - trees,       cottage, sea."
    !byte $00
txt_5902:    ; $5902
    !pet "The mist obscures the horizon."
    !byte $00
txt_5921:    ; $5921
    !pet "Wooden pilings support the pier beneath your feet."
    !byte $00
txt_5954:    ; $5954
    !pet "Dark windows - no light gleams from     within."
    !byte $00

cmd_examine_shore:    ; $5984
    LDA #$04
    STA $02
    LDA #<txt_5405                  ; The rocky shore lies below, waves against the rocks.
    STA $fb
    LDA #>txt_5405
    STA $fc
    JMP examine_here

cmd_examine_foam:    ; $5993
    LDA #$0a
    STA $02
    LDA #<txt_5440                  ; Pale foam that fades like ghosts as the waves retreat.
    STA $fb
    LDA #>txt_5440
    STA $fc
    JMP examine_here

cmd_examine_meadow:    ; $59a2
    LDA #$0b
    STA $02
    LDA #<txt_5477                  ; A verdant meadow stretches before you.
    STA $fb
    LDA #>txt_5477
    STA $fc
    JMP examine_here

cmd_examine_seaweed:    ; $59b1
    LDA #$00
    STA $02
    LDA #<txt_549e                  ; Seaweed clings to the rocks, slick with salt.
    STA $fb
    LDA #>txt_549e
    STA $fc
    JMP examine_here

cmd_examine_wind:    ; $59c0
    LDA current_room
    CMP #$08
    BEQ L59cf
    CMP #$1c
    BEQ L59d7
    JSR unknown_command
    RTS
L59cf:    ; $59cf
    LDA #<txt_54cc                  ; The wind whips around you, carrying the scent of the sea.
    LDY #>txt_54cc
    JSR print_message
    RTS
L59d7:    ; $59d7
    LDA #<txt_5506                  ; The wind pulls at your clothes at the cliff edge.
    LDY #>txt_5506
    JSR print_message
    RTS

cmd_examine_tower:    ; $59df
    LDA current_room
    CMP #$0d
    BEQ L59f6
    CMP #$19
    BEQ L59fe
    CMP #$21
    BEQ L5a06
    CMP #$08
    BEQ L5a0e
    JSR unknown_command
    RTS
L59f6:    ; $59f6
    LDA #<txt_553a                  ; The tower rises above, its bell silent and still.
    LDY #>txt_553a
    JSR print_message
    RTS
L59fe:    ; $59fe
    LDA #<txt_553a                  ; The tower rises above, its bell silent and still.
    LDY #>txt_553a
    JSR print_message
    RTS
L5a06:    ; $5a06
    LDA #<txt_553a                  ; The tower rises above, its bell silent and still.
    LDY #>txt_553a
    JSR print_message
    RTS
L5a0e:    ; $5a0e
    LDA #<txt_556d                  ; You stand within the lighthouse tower.
    LDY #>txt_556d
    JSR print_message
    RTS

cmd_examine_platform:    ; $5a16
    LDA #$08
    STA $02
    LDA #<txt_5594                  ; A metal platform encircled by the railing.
    STA $fb
    LDA #>txt_5594
    STA $fc
    JMP examine_here

cmd_examine_air:    ; $5a25
    LDA current_room
    CMP #$05
    BEQ L5a3c
    CMP #$0c
    BEQ L5a44
    CMP #$17
    BEQ L5a4c
    CMP #$19
    BEQ L5a54
    JSR unknown_command
    RTS
L5a3c:    ; $5a3c
    LDA #<txt_55c5                  ; The air is still and heavy with dust.
    LDY #>txt_55c5
    JSR print_message
    RTS
L5a44:    ; $5a44
    LDA #<txt_55eb                  ; Cool air whispers from within the cave.
    LDY #>txt_55eb
    JSR print_message
    RTS
L5a4c:    ; $5a4c
    LDA #<txt_5613                  ; The air is cool and damp.
    LDY #>txt_5613
    JSR print_message
    RTS
L5a54:    ; $5a54
    LDA #<txt_562d                  ; The air is cold and very still here.
    LDY #>txt_562d
    JSR print_message
    RTS

cmd_examine_dust:    ; $5a5c
    LDA current_room
    CMP #$05
    BEQ L5a6f
    CMP #$1f
    BEQ L5a77
    CMP #$20
    BEQ L5a77
    JSR unknown_command
    RTS
L5a6f:    ; $5a6f
    LDA #<txt_5652                  ; Dust hangs in the still air.
    LDY #>txt_5652
    JSR print_message
    RTS
L5a77:    ; $5a77
    LDA #<txt_566f                  ; Everything is dusty and long unused.
    LDY #>txt_566f
    JSR print_message
    RTS

cmd_examine_ceiling:    ; $5a7f
    LDA #$18
    STA $02
    LDA #<txt_5694                  ; Stalactites hang from the ceiling like frozen tears.
    STA $fb
    LDA #>txt_5694
    STA $fc
    JMP examine_here

cmd_examine_sky:    ; $5a8e
    LDA current_room
    CMP #$0b
    BEQ L5a9d
    CMP #$08
    BEQ L5a9d
    JSR unknown_command
    RTS
L5a9d:    ; $5a9d
    LDA #<txt_56ca                  ; The sky stretches above, misty in the distance.
    LDY #>txt_56ca
    JSR print_message
    RTS

cmd_examine_stone:    ; $5aa5
    LDA current_room
    CMP #$00
    BEQ L5ab8
    CMP #$0c
    BEQ L5ac0
    CMP #$1d
    BEQ L5ac8
    JSR unknown_command
    RTS
L5ab8:    ; $5ab8
    LDA #<txt_56fc                  ; Stone carved by wind, rain and countless feet.
    LDY #>txt_56fc
    JSR print_message
    RTS
L5ac0:    ; $5ac0
    LDA #<txt_572b                  ; Damp stone, secrets long forgotten.
    LDY #>txt_572b
    JSR print_message
    RTS
L5ac8:    ; $5ac8
    LDA #<txt_574f                  ; Waves soak the stone at the cliff base.
    LDY #>txt_574f
    JSR print_message
    RTS

cmd_examine_woods:    ; $5ad0
    LDA current_room
    CMP #$1a
    BEQ L5adf
    CMP #$1b
    BEQ L5ae7
    JSR unknown_command
    RTS
L5adf:    ; $5adf
    LDA #<txt_5777                  ; Thick woodland, ancient trees crowding close.
    LDY #>txt_5777
    JSR print_message
    RTS
L5ae7:    ; $5ae7
    LDA #<txt_5777                  ; Thick woodland, ancient trees crowding close.
    LDY #>txt_5777
    JSR print_message
    RTS

cmd_examine_pools:    ; $5aef
    LDA #$1d
    STA $02
    LDA #<txt_57a6                  ; Rock pools where timbers and rope lie tangled.
    STA $fb
    LDA #>txt_57a6
    STA $fc
    JMP examine_here

cmd_examine_hook:    ; $5afe
    LDA #$1e
    STA $02
    LDA #<txt_57d7                  ; A rusty hook from which the bucket hangs.
    STA $fb
    LDA #>txt_57d7
    STA $fc
    JMP examine_here

cmd_examine_darkness:    ; $5b0d
    LDA current_room
    CMP #$17
    BEQ L5b20
    CMP #$18
    BEQ L5b20
    CMP #$1e
    BEQ L5b28
    JSR unknown_command
    RTS
L5b20:    ; $5b20
    LDA #<txt_5806                  ; Darkness swallows the light below.
    LDY #>txt_5806
    JSR print_message
    RTS
L5b28:    ; $5b28
    LDA #<txt_5806                  ; Darkness swallows the light below.
    LDY #>txt_5806
    JSR print_message
    RTS

cmd_examine_blanket:    ; $5b30
    LDA #$20
    STA $02
    LDA #<txt_5829                  ; A blanket grey with dust, long unused.
    STA $fb
    LDA #>txt_5829
    STA $fc
    JMP examine_here

cmd_examine_washstand:    ; $5b3f
    LDA #$20
    STA $02
    LDA #<txt_5850                  ; A small washstand beneath the cracked mirror.
    STA $fb
    LDA #>txt_5850
    STA $fc
    JMP examine_here

cmd_examine_aisle:    ; $5b4e
    LDA #$19
    STA $02
    LDA #<txt_5880                  ; A narrow aisle between the wooden pews.
    STA $fb
    LDA #>txt_5880
    STA $fc
    JMP examine_here

cmd_examine_doorway:    ; $5b5d
    LDA #$19
    STA $02
    LDA #<txt_58a8                  ; A doorway leads outside the church.
    STA $fb
    LDA #>txt_58a8
    STA $fc
    JMP examine_here

cmd_examine_island:    ; $5b6c
    LDA #$21
    STA $02
    LDA #<txt_58cc                  ; The island spreads below - trees, cottage, sea.
    STA $fb
    LDA #>txt_58cc
    STA $fc
    JMP examine_here

cmd_examine_mist:    ; $5b7b
    LDA #$09
    STA $02
    LDA #<txt_5902                  ; The mist obscures the horizon.
    STA $fb
    LDA #>txt_5902
    STA $fc
    JMP examine_here

cmd_examine_pilings:    ; $5b8a
    LDA #$09
    STA $02
    LDA #<txt_5921                  ; Wooden pilings support the pier beneath your feet.
    STA $fb
    LDA #>txt_5921
    STA $fc
    JMP examine_here

cmd_examine_windows:    ; $5b99
    LDA current_room
    CMP #$0d
    BEQ L5ba8
    CMP #$21
    BEQ L5bb0
    JSR unknown_command
    RTS
L5ba8:    ; $5ba8
    LDA #<txt_5954                  ; Dark windows - no light gleams from within.
    LDY #>txt_5954
    JSR print_message
    RTS
L5bb0:    ; $5bb0
    LDA #<txt_4124                  ; Narrow windows let faint light filter through.
    LDY #>txt_4124
    JSR print_message
    RTS
txt_5bb8:    ; $5bb8
    !byte $12
    !pet "Empty Beach"
    !byte $92,$0d,$00
txt_5bc7:    ; $5bc7
    !pet "You stand on an empty beach, the sand   "
    !byte $00
txt_5bf0:    ; $5bf0
    !pet "stretching wide and pale beneath your   "
    !byte $00
txt_5c19:    ; $5c19
    !pet "feet. The gentle waves whisper secrets  "
    !byte $00
txt_5c42:    ; $5c42
    !pet "as they wash ashore, leaving foam that  "
    !byte $00
txt_5c6b:    ; $5c6b
    !pet "fades like ghosts. In the distance, a   "
    !byte $00
txt_5c94:    ; $5c94
    !pet "dark cave beckons from the rocky cliffs,"
    !byte $00
txt_5cbd:    ; $5cbd
    !pet "its mouth gapes like a wound in stone.    "
    !byte $00
txt_5ce8:    ; $5ce8
    !pet "key"
    !byte $00
txt_5cec:    ; $5cec
    !pet "lamp"
    !byte $00
txt_5cf1:    ; $5cf1
    !pet "handle"
    !byte $00
txt_5cf8:    ; $5cf8
    !pet "medallion"
    !byte $00
txt_5d02:    ; $5d02
    !pet "hammer"
    !byte $00
txt_5d09:    ; $5d09
    !pet "crystal"
    !byte $00
txt_5d11:    ; $5d11
    !pet "log"
    !byte $00
txt_5d15:    ; $5d15
    !pet "oil"
    !byte $00
txt_5d19:    ; $5d19
    !pet "Items: "
    !byte $00

room_10_empty_beach:    ; $5d21
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_5bb8                  ; Empty Beach
    LDY #>txt_5bb8
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_5bc7                  ; You stand on an empty beach, the sand
    LDY #>txt_5bc7
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_5bf0                  ; stretching wide and pale beneath your
    LDY #>txt_5bf0
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_5c19                  ; feet. The gentle waves whisper secrets
    LDY #>txt_5c19
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_5c42                  ; as they wash ashore, leaving foam that
    LDY #>txt_5c42
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_5c6b                  ; fades like ghosts. In the distance, a
    LDY #>txt_5c6b
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_5c94                  ; dark cave beckons from the rocky cliffs,
    LDY #>txt_5c94
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_5cbd                  ; its mouth gapes like a wound in stone.
    LDY #>txt_5cbd
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$0a
    JSR list_items
    RTS
txt_5da4:    ; $5da4
    !byte $12
    !pet "Grassy Land"
    !byte $92,$0d,$00
txt_5db3:    ; $5db3
    !pet "You are on grassy land beyond the beach"
    !byte $00
txt_5ddb:    ; $5ddb
    !pet "A narrow path winds through the verdant"
    !byte $00
txt_5e03:    ; $5e03
    !pet "meadow before you. To the east, an  old"
    !byte $00
txt_5e2b:    ; $5e2b
    !pet "church stands in the distance. Behind  "
    !byte $00
txt_5e53:    ; $5e53
    !pet "you, the lighthouse stands tall against"
    !byte $00
txt_5e7b:    ; $5e7b
    !pet "the sky, a beacon in the misty         "
    !byte $00
txt_5ea3:    ; $5ea3
    !pet "distance.                              "
    !byte $00
txt_5ecb:    ; $5ecb
    !pet "key"
    !byte $00
txt_5ecf:    ; $5ecf
    !pet "lamp"
    !byte $00
txt_5ed4:    ; $5ed4
    !pet "handle"
    !byte $00
txt_5edb:    ; $5edb
    !pet "medallion"
    !byte $00
txt_5ee5:    ; $5ee5
    !pet "hammer"
    !byte $00
txt_5eec:    ; $5eec
    !pet "crystal"
    !byte $00
txt_5ef4:    ; $5ef4
    !pet "log"
    !byte $00
txt_5ef8:    ; $5ef8
    !pet "oil"
    !byte $00
txt_5efc:    ; $5efc
    !pet "Items: "
    !byte $00

room_11_grassy_land:    ; $5f04
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_5da4                  ; Grassy Land
    LDY #>txt_5da4
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_5db3                  ; You are on grassy land beyond the beach
    LDY #>txt_5db3
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_5ddb                  ; A narrow path winds through the verdant
    LDY #>txt_5ddb
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_5e03                  ; meadow before you. To the east, an old
    LDY #>txt_5e03
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_5e2b                  ; church stands in the distance. Behind
    LDY #>txt_5e2b
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_5e53                  ; you, the lighthouse stands tall against
    LDY #>txt_5e53
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_5e7b                  ; the sky, a beacon in the misty
    LDY #>txt_5e7b
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #<txt_5ea3                  ; distance.
    LDY #>txt_5ea3
    JSR PRINT_STRING
    LDA #$0d
    JSR CHROUT
    LDA #$0b
    JSR list_items
    RTS
txt_5f87:    ; $5f87
    !byte $12
    !pet "Caves Entrance"
    !byte $92,$0d,$00
txt_5f99:    ; $5f99
    !pet "You stand before the cave entry, where  "
    !byte $00
txt_5fc2:    ; $5fc2
    !pet "the rocky cliffs rise like ancient      "
    !byte $00
txt_5feb:    ; $5feb
    !pet "guardians. The opening yawns dark and   "
    !byte $00
txt_6014:    ; $6014
    !pet "mysterious, swallowing the light that   "
    !byte $00
txt_603d:    ; $603d
    !pet "dares to venture near. Cool air whispers"
    !byte $00
txt_6066:    ; $6066
    !pet "from within, carrying the scent of damp "
    !byte $00
txt_608f:    ; $608f
    !pet "stone. A cave mouth gapes to the west.  "
    !byte $00
txt_60b8:    ; $60b8
    !pet "key"
    !byte $00
txt_60bc:    ; $60bc
    !pet "lamp"
    !byte $00
txt_60c1:    ; $60c1
    !pet "handle"
    !byte $00
txt_60c8:    ; $60c8
    !pet "medallion"
    !byte $00
txt_60d2:    ; $60d2
    !pet "hammer"
    !byte $00
txt_60d9:    ; $60d9
    !pet "crystal"
    !byte $00
txt_60e1:    ; $60e1
    !pet "log"
    !byte $00
txt_60e5:    ; $60e5
    !pet "oil"
    !byte $00
txt_60e9:    ; $60e9
    !pet "Items: "
    !byte $00

room_12_caves_entrance:    ; $60f1
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_5f87                  ; Caves Entrance
    LDY #>txt_5f87
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_5f99                  ; You stand before the cave entry, where
    LDY #>txt_5f99
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_5fc2                  ; the rocky cliffs rise like ancient
    LDY #>txt_5fc2
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_5feb                  ; guardians. The opening yawns dark and
    LDY #>txt_5feb
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6014                  ; mysterious, swallowing the light that
    LDY #>txt_6014
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_603d                  ; dares to venture near. Cool air whispers
    LDY #>txt_603d
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6066                  ; from within, carrying the scent of damp
    LDY #>txt_6066
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_608f                  ; stone. A cave mouth gapes to the west.
    LDY #>txt_608f
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$0c
    JSR list_items
    RTS
txt_6174:    ; $6174
    !byte $12
    !pet "Old Church"
    !byte $92,$0d,$00
txt_6182:    ; $6182
    !pet "You stand before the old church, small  "
    !byte $00
txt_61ab:    ; $61ab
    !pet "stone walls weathered by time and the   "
    !byte $00
txt_61d4:    ; $61d4
    !pet "elements. The windows are dark,no lights"
    !byte $00
txt_61fd:    ; $61fd
    !pet "gleam from within. A simple wooden door "
    !byte $00
txt_6226:    ; $6226
    !pet "stands open, its surface worn smooth by "
    !byte $00
txt_624f:    ; $624f
    !pet "countless hands. The bell tower rises   "
    !byte $00
txt_6278:    ; $6278
    !pet "silently above. A doorway leads east.   "
    !byte $00
txt_62a1:    ; $62a1
    !pet "key"
    !byte $00
txt_62a5:    ; $62a5
    !pet "lamp"
    !byte $00
txt_62aa:    ; $62aa
    !pet "handle"
    !byte $00
txt_62b1:    ; $62b1
    !pet "medallion"
    !byte $00
txt_62bb:    ; $62bb
    !pet "hammer"
    !byte $00
txt_62c2:    ; $62c2
    !pet "crystal"
    !byte $00
txt_62ca:    ; $62ca
    !pet "log"
    !byte $00
txt_62ce:    ; $62ce
    !pet "oil"
    !byte $00
txt_62d2:    ; $62d2
    !pet "Items: "
    !byte $00

room_13_old_church:    ; $62da
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6174                  ; Old Church
    LDY #>txt_6174
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6182                  ; You stand before the old church, small
    LDY #>txt_6182
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_61ab                  ; stone walls weathered by time and the
    LDY #>txt_61ab
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_61d4                  ; elements. The windows are dark,no lights
    LDY #>txt_61d4
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_61fd                  ; gleam from within. A simple wooden door
    LDY #>txt_61fd
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6226                  ; stands open, its surface worn smooth by
    LDY #>txt_6226
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_624f                  ; countless hands. The bell tower rises
    LDY #>txt_624f
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6278                  ; silently above. A doorway leads east.
    LDY #>txt_6278
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$0d
    JSR list_items
    RTS
txt_635d:    ; $635d
    !byte $12
    !pet "Secret Cave"
    !byte $92,$0d,$00
txt_636c:    ; $636c
    !pet "A hidden entrance leads into a dark cave"
    !byte $00
txt_6395:    ; $6395
    !pet "The air is cool and damp. Strange       "
    !byte $00
txt_63be:    ; $63be
    !pet "markings cover the walls, carved by     "
    !byte $00
txt_63e7:    ; $63e7
    !pet "unknown hands. A strip of darker stone  "
    !byte $00
txt_6410:    ; $6410
    !pet "threads through the wall; something     "
    !byte $00
txt_6439:    ; $6439
    !pet "glints feebly within. You hear water    "
    !byte $00
txt_6462:    ; $6462
    !pet "dripping ahead. The air feels ancient.  "
    !byte $00
txt_648b:    ; $648b
    !pet "key"
    !byte $00
txt_648f:    ; $648f
    !pet "lamp"
    !byte $00
txt_6494:    ; $6494
    !pet "handle"
    !byte $00
txt_649b:    ; $649b
    !pet "medallion"
    !byte $00
txt_64a5:    ; $64a5
    !pet "hammer"
    !byte $00
txt_64ac:    ; $64ac
    !pet "crystal"
    !byte $00
txt_64b4:    ; $64b4
    !pet "log"
    !byte $00
txt_64b8:    ; $64b8
    !pet "oil"
    !byte $00
txt_64bc:    ; $64bc
    !pet "Items: "
    !byte $00

room_23_secret_cave:    ; $64c4
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_635d                  ; Secret Cave
    LDY #>txt_635d
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_636c                  ; A hidden entrance leads into a dark cave
    LDY #>txt_636c
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6395                  ; The air is cool and damp. Strange
    LDY #>txt_6395
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_63be                  ; markings cover the walls, carved by
    LDY #>txt_63be
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_63e7                  ; unknown hands. A strip of darker stone
    LDY #>txt_63e7
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6410                  ; threads through the wall; something
    LDY #>txt_6410
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6439                  ; glints feebly within. You hear water
    LDY #>txt_6439
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6462                  ; dripping ahead. The air feels ancient.
    LDY #>txt_6462
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$17
    JSR list_items
    RTS
txt_6547:    ; $6547
    !byte $12
    !pet "Inside Cave"
    !byte $92,$0d,$00
txt_6556:    ; $6556
    !pet "You are deep inside the cave. The walls "
    !byte $00
txt_657f:    ; $657f
    !pet "glow faintly with phosphorescent moss.  "
    !byte $00
txt_65a8:    ; $65a8
    !pet "Stalactites hang from the ceiling like  "
    !byte $00
txt_65d1:    ; $65d1
    !pet "frozen tears. The passage continues     "
    !byte $00
txt_65fa:    ; $65fa
    !pet "deeper into the darkness, and you can   "
    !byte $00
txt_6623:    ; $6623
    !pet "hear the echo of dripping water. The air"
    !byte $00
txt_664c:    ; $664c
    !pet "is heavy with ancient mystery. East lies"
    !byte $00
txt_6675:    ; $6675
    !pet "It's dark. I hear water dripping. I see "
    !byte $00
txt_669e:    ; $669e
    !pet "an exit to the east.                    "
    !byte $00
txt_66c7:    ; $66c7
    !pet "key"
    !byte $00
txt_66cb:    ; $66cb
    !pet "lamp"
    !byte $00
txt_66d0:    ; $66d0
    !pet "handle"
    !byte $00
txt_66d7:    ; $66d7
    !pet "medallion"
    !byte $00
txt_66e1:    ; $66e1
    !pet "hammer"
    !byte $00
txt_66e8:    ; $66e8
    !pet "crystal"
    !byte $00
txt_66f0:    ; $66f0
    !pet "log"
    !byte $00
txt_66f4:    ; $66f4
    !pet "oil"
    !byte $00
txt_66f8:    ; $66f8
    !pet "Items: "
    !byte $00

room_24_inside_cave:    ; $6700
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6547                  ; Inside Cave
    LDY #>txt_6547
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA lamp_pos
    CMP #$ff
    BEQ L674b
    LDA #<txt_6675                  ; It's dark. I hear water dripping. I see
    LDY #>txt_6675
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_669e                  ; an exit to the east.
    LDY #>txt_669e
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    JMP L679f
L674b:    ; $674b
    LDA #<txt_6556                  ; You are deep inside the cave. The walls
    LDY #>txt_6556
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_657f                  ; glow faintly with phosphorescent moss.
    LDY #>txt_657f
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_65a8                  ; Stalactites hang from the ceiling like
    LDY #>txt_65a8
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_65d1                  ; frozen tears. The passage continues
    LDY #>txt_65d1
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_65fa                  ; deeper into the darkness, and you can
    LDY #>txt_65fa
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6623                  ; hear the echo of dripping water. The air
    LDY #>txt_6623
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_664c                  ; is heavy with ancient mystery. East lies
    LDY #>txt_664c
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
L679f:    ; $679f
    LDA #$18
    JSR list_items
    RTS
txt_67a5:    ; $67a5
    !byte $12
    !pet "Inside Church"
    !byte $92,$0d,$00
txt_67b6:    ; $67b6
    !pet "You are inside the old church. Dust     "
    !byte $00
txt_67df:    ; $67df
    !pet "hangs in dim light from stained glass.  "
    !byte $00
txt_6808:    ; $6808
    !pet "Wooden pews line the narrow aisle.      "
    !byte $00
txt_6831:    ; $6831
    !pet "The altar stands at the far end. Steps  "
    !byte $00
txt_685a:    ; $685a
    !pet "lead up into the tower above. A doorway "
    !byte $00
txt_6883:    ; $6883
    !pet "leads west, back outside. The air is    "
    !byte $00
txt_68ac:    ; $68ac
    !pet "cold and very still here.               "
    !byte $00
txt_68d5:    ; $68d5
    !pet "key"
    !byte $00
txt_68d9:    ; $68d9
    !pet "lamp"
    !byte $00
txt_68de:    ; $68de
    !pet "handle"
    !byte $00
txt_68e5:    ; $68e5
    !pet "medallion"
    !byte $00
txt_68ef:    ; $68ef
    !pet "hammer"
    !byte $00
txt_68f6:    ; $68f6
    !pet "crystal"
    !byte $00
txt_68fe:    ; $68fe
    !pet "log"
    !byte $00
txt_6902:    ; $6902
    !pet "oil"
    !byte $00
txt_6906:    ; $6906
    !pet "Items: "
    !byte $00

room_25_inside_church:    ; $690e
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_67a5                  ; Inside Church
    LDY #>txt_67a5
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_67b6                  ; You are inside the old church. Dust
    LDY #>txt_67b6
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_67df                  ; hangs in dim light from stained glass.
    LDY #>txt_67df
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6808                  ; Wooden pews line the narrow aisle.
    LDY #>txt_6808
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6831                  ; The altar stands at the far end. Steps
    LDY #>txt_6831
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_685a                  ; lead up into the tower above. A doorway
    LDY #>txt_685a
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6883                  ; leads west, back outside. The air is
    LDY #>txt_6883
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_68ac                  ; cold and very still here.
    LDY #>txt_68ac
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$19
    JSR list_items
    RTS
txt_6991:    ; $6991
    !byte $12
    !pet "Woods"
    !byte $92,$0d,$00
txt_699a:    ; $699a
    !pet "You stand in thick woodland. Ancient    "
    !byte $00
txt_69c3:    ; $69c3
    !pet "trees crowd close, their branches       "
    !byte $00
txt_69ec:    ; $69ec
    !pet "twisted and hung with grey moss. Light  "
    !byte $00
txt_6a15:    ; $6a15
    !pet "filters down in pale shafts; the air    "
    !byte $00
txt_6a3e:    ; $6a3e
    !pet "is still and cool. Somewhere a twig     "
    !byte $00
txt_6a67:    ; $6a67
    !pet "snaps. To the south, the way back to    "
    !byte $00
txt_6a90:    ; $6a90
    !pet "the church lies through the undergrowth."
    !byte $00
txt_6ab9:    ; $6ab9
    !pet "key"
    !byte $00
txt_6abd:    ; $6abd
    !pet "lamp"
    !byte $00
txt_6ac2:    ; $6ac2
    !pet "handle"
    !byte $00
txt_6ac9:    ; $6ac9
    !pet "medallion"
    !byte $00
txt_6ad3:    ; $6ad3
    !pet "hammer"
    !byte $00
txt_6ada:    ; $6ada
    !pet "crystal"
    !byte $00
txt_6ae2:    ; $6ae2
    !pet "log"
    !byte $00
txt_6ae6:    ; $6ae6
    !pet "oil"
    !byte $00
txt_6aea:    ; $6aea
    !pet "Items: "
    !byte $00

room_26_woods:    ; $6af2
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6991                  ; Woods
    LDY #>txt_6991
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_699a                  ; You stand in thick woodland. Ancient
    LDY #>txt_699a
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_69c3                  ; trees crowd close, their branches
    LDY #>txt_69c3
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_69ec                  ; twisted and hung with grey moss. Light
    LDY #>txt_69ec
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6a15                  ; filters down in pale shafts; the air
    LDY #>txt_6a15
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6a3e                  ; is still and cool. Somewhere a twig
    LDY #>txt_6a3e
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6a67                  ; snaps. To the south, the way back to
    LDY #>txt_6a67
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6a90                  ; the church lies through the undergrowth.
    LDY #>txt_6a90
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$1a
    JSR list_items
    RTS
txt_6b75:    ; $6b75
    !byte $12
    !pet "Old Cottage"
    !byte $92,$0d,$00
txt_6b84:    ; $6b84
    !pet "You stand before a small, neglected     "
    !byte $00
txt_6bad:    ; $6bad
    !pet "cottage. The walls are stone and        "
    !byte $00
txt_6bd6:    ; $6bd6
    !pet "weathered; the roof sags. A doorway     "
    !byte $00
txt_6bff:    ; $6bff
    !pet "leads north into the cottage. No sound  "
    !byte $00
txt_6c28:    ; $6c28
    !pet "or light comes from within. To the south"
    !byte $00
txt_6c51:    ; $6c51
    !pet "the path returns through the woods.     "
    !byte $00
txt_6c7a:    ; $6c7a
    !pet "                                        "
    !byte $00
txt_6ca3:    ; $6ca3
    !pet "key"
    !byte $00
txt_6ca7:    ; $6ca7
    !pet "lamp"
    !byte $00
txt_6cac:    ; $6cac
    !pet "handle"
    !byte $00
txt_6cb3:    ; $6cb3
    !pet "medallion"
    !byte $00
txt_6cbd:    ; $6cbd
    !pet "hammer"
    !byte $00
txt_6cc4:    ; $6cc4
    !pet "crystal"
    !byte $00
txt_6ccc:    ; $6ccc
    !pet "log"
    !byte $00
txt_6cd0:    ; $6cd0
    !pet "oil"
    !byte $00
txt_6cd4:    ; $6cd4
    !pet "Items: "
    !byte $00

room_27_old_cottage:    ; $6cdc
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6b75                  ; Old Cottage
    LDY #>txt_6b75
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6b84                  ; You stand before a small, neglected
    LDY #>txt_6b84
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6bad                  ; cottage. The walls are stone and
    LDY #>txt_6bad
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6bd6                  ; weathered; the roof sags. A doorway
    LDY #>txt_6bd6
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6bff                  ; leads north into the cottage. No sound
    LDY #>txt_6bff
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6c28                  ; or light comes from within. To the south
    LDY #>txt_6c28
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6c51                  ; the path returns through the woods.
    LDY #>txt_6c51
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6c7a
    LDY #>txt_6c7a
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$1b
    JSR list_items
    RTS
txt_6d5f:    ; $6d5f
    !byte $12
    !pet "Cliff Edge"
    !byte $92,$0d,$00
txt_6d6d:    ; $6d6d
    !pet "You stand at the edge of a high cliff.  "
    !byte $00
txt_6d96:    ; $6d96
    !pet "The sea churns on the rocks far below.  "
    !byte $00
txt_6dbf:    ; $6dbf
    !pet "A rope is tied to a stake and drops over"
    !byte $00
txt_6de8:    ; $6de8
    !pet "the edge, down to the rocks below.  The "
    !byte $00
txt_6e11:    ; $6e11
    !pet "wind pulls at your clothes. There is an "
    !byte $00
txt_6e3a:    ; $6e3a
    !pet "exit down by the rope. West, the path   "
    !byte $00
txt_6e63:    ; $6e63
    !pet "leads back toward the cottage.          "
    !byte $00
txt_6e8c:    ; $6e8c
    !pet "key"
    !byte $00
txt_6e90:    ; $6e90
    !pet "lamp"
    !byte $00
txt_6e95:    ; $6e95
    !pet "handle"
    !byte $00
txt_6e9c:    ; $6e9c
    !pet "medallion"
    !byte $00
txt_6ea6:    ; $6ea6
    !pet "hammer"
    !byte $00
txt_6ead:    ; $6ead
    !pet "crystal"
    !byte $00
txt_6eb5:    ; $6eb5
    !pet "log"
    !byte $00
txt_6eb9:    ; $6eb9
    !pet "oil"
    !byte $00
txt_6ebd:    ; $6ebd
    !pet "Items: "
    !byte $00

room_28_cliff_edge:    ; $6ec5
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6d5f                  ; Cliff Edge
    LDY #>txt_6d5f
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6d6d                  ; You stand at the edge of a high cliff.
    LDY #>txt_6d6d
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6d96                  ; The sea churns on the rocks far below.
    LDY #>txt_6d96
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6dbf                  ; A rope is tied to a stake and drops over
    LDY #>txt_6dbf
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6de8                  ; the edge, down to the rocks below. The
    LDY #>txt_6de8
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6e11                  ; wind pulls at your clothes. There is an
    LDY #>txt_6e11
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6e3a                  ; exit down by the rope. West, the path
    LDY #>txt_6e3a
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6e63                  ; leads back toward the cottage.
    LDY #>txt_6e63
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$1c
    JSR list_items
    RTS
txt_6f48:    ; $6f48
    !byte $12
    !pet "Rocks Below"
    !byte $92,$0d,$00
txt_6f57:    ; $6f57
    !pet "You are at the bottom of the cliff on   "
    !byte $00
txt_6f80:    ; $6f80
    !pet "the rocks. Waves crash around you,      "
    !byte $00
txt_6fa9:    ; $6fa9
    !pet "soaking the stone. A small boat has been"
    !byte $00
txt_6fd2:    ; $6fd2
    !pet "smashed into the rocks-timbers and rope "
    !byte $00
txt_6ffb:    ; $6ffb
    !pet "tangled in the pools. There is an exit  "
    !byte $00
txt_7024:    ; $7024
    !pet "up by the rope. The cliff walls rise.   "
    !byte $00
txt_704d:    ; $704d
    !pet "key"
    !byte $00
txt_7051:    ; $7051
    !pet "lamp"
    !byte $00
txt_7056:    ; $7056
    !pet "handle"
    !byte $00
txt_705d:    ; $705d
    !pet "medallion"
    !byte $00
txt_7067:    ; $7067
    !pet "hammer"
    !byte $00
txt_706e:    ; $706e
    !pet "crystal"
    !byte $00
txt_7076:    ; $7076
    !pet "log"
    !byte $00
txt_707a:    ; $707a
    !pet "oil"
    !byte $00
txt_707e:    ; $707e
    !pet "Items: "
    !byte $00

room_29_rocks_below:    ; $7086
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6f48                  ; Rocks Below
    LDY #>txt_6f48
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_6f57                  ; You are at the bottom of the cliff on
    LDY #>txt_6f57
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6f80                  ; the rocks. Waves crash around you,
    LDY #>txt_6f80
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6fa9                  ; soaking the stone. A small boat has been
    LDY #>txt_6fa9
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6fd2                  ; smashed into the rocks-timbers and rope
    LDY #>txt_6fd2
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_6ffb                  ; tangled in the pools. There is an exit
    LDY #>txt_6ffb
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7024                  ; up by the rope. The cliff walls rise.
    LDY #>txt_7024
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$1d
    JSR list_items
    RTS
txt_70fd:    ; $70fd
    !byte $12
    !pet "The Well"
    !byte $92,$0d,$00
txt_7109:    ; $7109
    !pet "You stand beside an old stone well. The "
    !byte $00
txt_7132:    ; $7132
    !pet "curb is worn smooth; a wooden bucket    "
    !byte $00
txt_715b:    ; $715b
    !pet "hangs from a rusty hook. The opening    "
    !byte $00
txt_7184:    ; $7184
    !pet "drops into darkness. You hear nothing   "
    !byte $00
txt_71ad:    ; $71ad
    !pet "from below. North, the path leads back  "
    !byte $00
txt_71d6:    ; $71d6
    !pet "to the church.                          "
    !byte $00
txt_71ff:    ; $71ff
    !pet "key"
    !byte $00
txt_7203:    ; $7203
    !pet "lamp"
    !byte $00
txt_7208:    ; $7208
    !pet "handle"
    !byte $00
txt_720f:    ; $720f
    !pet "medallion"
    !byte $00
txt_7219:    ; $7219
    !pet "hammer"
    !byte $00
txt_7220:    ; $7220
    !pet "crystal"
    !byte $00
txt_7228:    ; $7228
    !pet "log"
    !byte $00
txt_722c:    ; $722c
    !pet "oil"
    !byte $00
txt_7230:    ; $7230
    !pet "Items: "
    !byte $00

room_30_the_well:    ; $7238
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_70fd                  ; The Well
    LDY #>txt_70fd
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_7109                  ; You stand beside an old stone well. The
    LDY #>txt_7109
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7132                  ; curb is worn smooth; a wooden bucket
    LDY #>txt_7132
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_715b                  ; hangs from a rusty hook. The opening
    LDY #>txt_715b
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7184                  ; drops into darkness. You hear nothing
    LDY #>txt_7184
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_71ad                  ; from below. North, the path leads back
    LDY #>txt_71ad
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_71d6                  ; to the church.
    LDY #>txt_71d6
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$1e
    JSR list_items
    RTS
txt_72af:    ; $72af
    !byte $12
    !pet "Living Room"
    !byte $92,$0d,$00
txt_72be:    ; $72be
    !pet "You are in the cottage living area. A   "
    !byte $00
txt_72e7:    ; $72e7
    !pet "cold fireplace, a small stove, and a    "
    !byte $00
txt_7310:    ; $7310
    !pet "table with one chair.Everything is dusty"
    !byte $00
txt_7339:    ; $7339
    !pet "and long unused. A doorway leads south, "
    !byte $00
txt_7362:    ; $7362
    !pet "and an exit leads east to the bedroom.  "
    !byte $00
txt_738b:    ; $738b
    !pet "                                        "
    !byte $00
txt_73b4:    ; $73b4
    !pet "                                        "
    !byte $00
txt_73dd:    ; $73dd
    !pet "key"
    !byte $00
txt_73e1:    ; $73e1
    !pet "lamp"
    !byte $00
txt_73e6:    ; $73e6
    !pet "handle"
    !byte $00
txt_73ed:    ; $73ed
    !pet "medallion"
    !byte $00
txt_73f7:    ; $73f7
    !pet "hammer"
    !byte $00
txt_73fe:    ; $73fe
    !pet "crystal"
    !byte $00
txt_7406:    ; $7406
    !pet "log"
    !byte $00
txt_740a:    ; $740a
    !pet "oil"
    !byte $00
txt_740e:    ; $740e
    !pet "Items: "
    !byte $00

room_31_living_room:    ; $7416
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_72af                  ; Living Room
    LDY #>txt_72af
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_72be                  ; You are in the cottage living area. A
    LDY #>txt_72be
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_72e7                  ; cold fireplace, a small stove, and a
    LDY #>txt_72e7
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7310                  ; table with one chair.Everything is dusty
    LDY #>txt_7310
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7339                  ; and long unused. A doorway leads south,
    LDY #>txt_7339
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7362                  ; and an exit leads east to the bedroom.
    LDY #>txt_7362
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_738b
    LDY #>txt_738b
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_73b4
    LDY #>txt_73b4
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$1f
    JSR list_items
    RTS
txt_7499:    ; $7499
    !byte $12
    !pet "Bedroom"
    !byte $92,$0d,$00
txt_74a4:    ; $74a4
    !pet "You are in the cottage bedroom. A narrow"
    !byte $00
txt_74cd:    ; $74cd
    !pet "bed stands against the wall, the blanket"
    !byte $00
txt_74f6:    ; $74f6
    !pet "grey with dust. A wooden wardrobe with  "
    !byte $00
txt_751f:    ; $751f
    !pet "a stuck door, and a cracked mirror above"
    !byte $00
txt_7548:    ; $7548
    !pet "a small washstand. No one has slept here"
    !byte $00
txt_7571:    ; $7571
    !pet "in years. To the west, a doorway leads  "
    !byte $00
txt_759a:    ; $759a
    !pet "back to the living room.                "
    !byte $00
txt_75c3:    ; $75c3
    !pet "key"
    !byte $00
txt_75c7:    ; $75c7
    !pet "lamp"
    !byte $00
txt_75cc:    ; $75cc
    !pet "handle"
    !byte $00
txt_75d3:    ; $75d3
    !pet "medallion"
    !byte $00
txt_75dd:    ; $75dd
    !pet "hammer"
    !byte $00
txt_75e4:    ; $75e4
    !pet "crystal"
    !byte $00
txt_75ec:    ; $75ec
    !pet "log"
    !byte $00
txt_75f0:    ; $75f0
    !pet "oil"
    !byte $00
txt_75f4:    ; $75f4
    !pet "Items: "
    !byte $00

room_32_bedroom:    ; $75fc
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_7499                  ; Bedroom
    LDY #>txt_7499
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_74a4                  ; You are in the cottage bedroom. A narrow
    LDY #>txt_74a4
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_74cd                  ; bed stands against the wall, the blanket
    LDY #>txt_74cd
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_74f6                  ; grey with dust. A wooden wardrobe with
    LDY #>txt_74f6
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_751f                  ; a stuck door, and a cracked mirror above
    LDY #>txt_751f
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7548                  ; a small washstand. No one has slept here
    LDY #>txt_7548
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7571                  ; in years. To the west, a doorway leads
    LDY #>txt_7571
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_759a                  ; back to the living room.
    LDY #>txt_759a
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$20
    JSR list_items
    RTS
txt_767f:    ; $767f
    !byte $12
    !pet "Church Tower"
    !byte $92,$0d,$00
txt_768f:    ; $768f
    !pet "You are at the top of the tower. Faint  "
    !byte $00
txt_76b8:    ; $76b8
    !pet "light filters through narrow windows.   "
    !byte $00
txt_76e1:    ; $76e1
    !pet "The bell hangs above you. A rope dangles"
    !byte $00
txt_770a:    ; $770a
    !pet "within reach. You can see the island    "
    !byte $00
txt_7733:    ; $7733
    !pet "below - trees, the old cottage, the sea."
    !byte $00
txt_775c:    ; $775c
    !pet "The steps lead back down into the church"
    !byte $00
txt_7785:    ; $7785
    !pet "below.                                  "
    !byte $00
txt_77ae:    ; $77ae
    !pet "key"
    !byte $00
txt_77b2:    ; $77b2
    !pet "lamp"
    !byte $00
txt_77b7:    ; $77b7
    !pet "handle"
    !byte $00
txt_77be:    ; $77be
    !pet "medallion"
    !byte $00
txt_77c8:    ; $77c8
    !pet "hammer"
    !byte $00
txt_77cf:    ; $77cf
    !pet "crystal"
    !byte $00
txt_77d7:    ; $77d7
    !pet "log"
    !byte $00
txt_77db:    ; $77db
    !pet "oil"
    !byte $00
txt_77df:    ; $77df
    !pet "Items: "
    !byte $00

room_33_church_tower:    ; $77e7
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_767f                  ; Church Tower
    LDY #>txt_767f
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR show_exits
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_768f                  ; You are at the top of the tower. Faint
    LDY #>txt_768f
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_76b8                  ; light filters through narrow windows.
    LDY #>txt_76b8
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_76e1                  ; The bell hangs above you. A rope dangles
    LDY #>txt_76e1
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_770a                  ; within reach. You can see the island
    LDY #>txt_770a
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7733                  ; below - trees, the old cottage, the sea.
    LDY #>txt_7733
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_775c                  ; The steps lead back down into the church
    LDY #>txt_775c
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7785                  ; below.
    LDY #>txt_7785
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #$21
    JSR list_items
    RTS
txt_786a:    ; $786a
    !byte $12
    !pet "The Light Is Gone"
    !byte $92,$0d,$00
txt_787f:    ; $787f
    !pet "The beam collapses into darkness.       "
    !byte $00
txt_78a8:    ; $78a8
    !pet "A cold weight settles in the still air. "
    !byte $00
txt_78d1:    ; $78d1
    !pet "Footsteps gather where no one stands.   "
    !byte $00
txt_78fa:    ; $78fa
    !pet "Without the light, the barrier fails.   "
    !byte $00
txt_7923:    ; $7923
    !pet "You are not alone in the failing dark.  "
    !byte $00
txt_794c:    ; $794c
    !pet "Whatever waited has found you at last.  "
    !byte $00
txt_7975:    ; $7975
    !pet "Type PLAY AGAIN to restart, or EXIT.    "
    !byte $00

room_34_the_light_is_gone:    ; $799e
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_786a                  ; The Light Is Gone
    LDY #>txt_786a
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_787f                  ; The beam collapses into darkness.
    LDY #>txt_787f
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_78a8                  ; A cold weight settles in the still air.
    LDY #>txt_78a8
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_78d1                  ; Footsteps gather where no one stands.
    LDY #>txt_78d1
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_78fa                  ; Without the light, the barrier fails.
    LDY #>txt_78fa
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7923                  ; You are not alone in the failing dark.
    LDY #>txt_7923
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_794c                  ; Whatever waited has found you at last.
    LDY #>txt_794c
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_7975                  ; Type PLAY AGAIN to restart, or EXIT.
    LDY #>txt_7975
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    RTS
    !fill 7, 0

enable_split:    ; $7a20
    SEI
    LDA #$7f
    STA CIA1_ICR
    LDA CIA1_ICR
    LDA #$00
    LDX #<raster_irq
    LDY #>raster_irq
    JSR set_raster
    LDA #$1b
    STA VIC_CTRL1
    CLI
    RTS

; Interrupt raster. Bitmap multicolore in alto, testo dal raster $99.
raster_irq:    ; $7a39
    PHA
    TXA
    PHA
    TYA
    PHA
    LDA #$00
L7a40:    ; $7a40
    CMP RASTER
    BNE L7a40
    LDY #$0a
L7a47:    ; $7a47
    DEY
    BNE L7a47
    LDA VIC_CTRL1
    ORA #$20
    STA VIC_CTRL1
    LDA VIC_CTRL2
    ORA #$10
    STA VIC_CTRL2
    LDA #$78
    STA VIC_MEM
    LDA CIA2_PRA
    AND #$fc
    ORA #$01
    STA CIA2_PRA
    LDA #$18
    STA VIC_MEM
    LDA #$99
L7a70:    ; $7a70
    CMP RASTER
    BNE L7a70
    LDY #$0a
L7a77:    ; $7a77
    DEY
    BNE L7a77
    LDA #$c8
    STA VIC_CTRL2
    LDA #$1b
    STA VIC_CTRL1
    LDA #$17
    STA VIC_MEM
    LDA CIA2_PRA
    AND #$fc
    ORA #$03
    STA CIA2_PRA
    LDA #$01
    STA VIC_IRQ
    PLA
    TAY
    PLA
    TAX
    PLA
    JMP IRQ_END

set_raster:    ; $7aa0
    STX IRQ_LO
    STY IRQ_HI
    STA RASTER
    LDA #$01
    STA VIC_IRQ
    STA VIC_IMR
    RTS

; Carica il Koala e copia matrice video e RAM dei colori.
load_koala:    ; $7ab2
    LDA $01
    STA memory_config
    LDA #$01
    LDX #$08
    LDY #$00
    JSR SETLFS
    LDA #$00
    LDX #$00
    LDY #$a0
    JSR LOAD
    BCC L7ad0
    JSR read_koala_channel
    BCS L7b1f
L7ad0:    ; $7ad0
    LDA memory_config
    PHA
    AND #$fe
    STA $01
    LDA $c710
    STA BACKGROUND
    LDA #$00
    STA BORDER
    LDX #$fa
L7ae5:    ; $7ae5
    LDA $bf3f,X
    STA $83ff,X
    LDA $c039,X
    STA $84f9,X
    LDA $c133,X
    STA $85f3,X
    LDA $c22d,X
    STA $86ed,X
    LDA $c327,X
    STA $d7ff,X
    LDA $c421,X
    STA $d8f9,X
    LDA $c51b,X
    STA $d9f3,X
    LDA $c615,X
    STA $daed,X
    DEX
    BNE L7ae5
    PLA
    STA $01
    JSR sub_7cde
    RTS
L7b1f:    ; $7b1f
    LDA memory_config
    STA $01
    RTS

read_koala_channel:    ; $7b25
    LDA #$01
    JSR CLOSE
    LDA #$01
    LDX #$08
    LDY #$02
    JSR SETLFS
    JSR OPEN
    BCS L7ba5
    LDA #$01
    JSR CHKIN
    BCS L7b9d
    LDA #$00
    STA $fb
    LDA #$a0
    STA $fc
    JSR CHRIN
    STA $02
    JSR CHRIN
    STA $03
    LDA $02
    CMP #$00
    BNE L7b61
    LDA $03
    CMP #$60
    BEQ L7b77
    CMP #$a0
    BEQ L7b77
L7b61:    ; $7b61
    LDY #$00
    LDA $02
    STA ($fb),Y
    INC $fb
    BNE L7b6d
    INC $fc
L7b6d:    ; $7b6d
    LDA $03
    STA ($fb),Y
    INC $fb
    BNE L7b77
    INC $fc
L7b77:    ; $7b77
    JSR READST
    BEQ L7b83
    CMP #$40
    BEQ L7b93
    JMP L7b9d
L7b83:    ; $7b83
    JSR CHRIN
    LDY #$00
    STA ($fb),Y
    INC $fb
    BNE L7b77
    INC $fc
    JMP L7b77
L7b93:    ; $7b93
    JSR CLRCHN
    LDA #$01
    JSR CLOSE
    CLC
    RTS
L7b9d:    ; $7b9d
    JSR CLRCHN
    LDA #$01
    JSR CLOSE
L7ba5:    ; $7ba5
    SEC
    RTS

bitmap_mode:    ; $7ba7
    LDA VIC_CTRL1
    ORA #$20
    STA VIC_CTRL1
    LDA VIC_CTRL2
    ORA #$10
    STA VIC_CTRL2
    LDA #$18
    STA VIC_MEM
    LDA CIA2_PRA
    AND #$fc
    ORA #$01
    STA CIA2_PRA
    RTS

; Scelta del file per numero di stanza. Il molo usa 06A e poi 06B.
choose_koala:    ; $7bc7
    LDA current_room
    CMP #$09
    BNE L7bed
    LDA pier_seen
    BEQ L7be0
    LDA #$07
    LDX #<file_06b_kla              ; 06b.kla
    LDY #>file_06b_kla
    JSR SETNAM
    JSR load_koala
    RTS
L7be0:    ; $7be0
    LDA #$07
    LDX #<file_06a_kla              ; 06a.kla
    LDY #>file_06a_kla
    JSR SETNAM
    JSR load_koala
    RTS
L7bed:    ; $7bed
    LDA current_room
    CMP #$0a
    BNE L7bf9
    LDX #$12
    JMP L7c8b
L7bf9:    ; $7bf9
    CMP #$0b
    BNE L7c02
    LDX #$14
    JMP L7c8b
L7c02:    ; $7c02
    CMP #$0c
    BNE L7c0b
    LDX #$16
    JMP L7c8b
L7c0b:    ; $7c0b
    CMP #$0d
    BNE L7c14
    LDX #$18
    JMP L7c8b
L7c14:    ; $7c14
    CMP #$17
    BNE L7c1d
    LDX #$1a
    JMP L7c8b
L7c1d:    ; $7c1d
    CMP #$18
    BNE L7c26
    LDX #$1c
    JMP L7c8b
L7c26:    ; $7c26
    CMP #$19
    BNE L7c2f
    LDX #$1e
    JMP L7c8b
L7c2f:    ; $7c2f
    CMP #$1a
    BNE L7c38
    LDX #$20
    JMP L7c8b
L7c38:    ; $7c38
    CMP #$1b
    BNE L7c41
    LDX #$22
    JMP L7c8b
L7c41:    ; $7c41
    CMP #$1c
    BNE L7c4a
    LDX #$24
    JMP L7c8b
L7c4a:    ; $7c4a
    CMP #$1d
    BNE L7c53
    LDX #$26
    JMP L7c8b
L7c53:    ; $7c53
    CMP #$1e
    BNE L7c5c
    LDX #$28
    JMP L7c8b
L7c5c:    ; $7c5c
    CMP #$1f
    BNE L7c65
    LDX #$2a
    JMP L7c8b
L7c65:    ; $7c65
    CMP #$20
    BNE L7c6e
    LDX #$2c
    JMP L7c8b
L7c6e:    ; $7c6e
    CMP #$21
    BNE L7c77
    LDX #$2e
    JMP L7c8b
L7c77:    ; $7c77
    CMP #$22
    BNE L7c80
    LDX #$30
    JMP L7c8b
L7c80:    ; $7c80
    CMP #$23
    BNE L7c89
    LDX #$32
    JMP L7c8b
L7c89:    ; $7c89
    ASL A
    TAX
L7c8b:    ; $7c8b
    CPX #$34
    BCS L7caa
    LDA image_table,X
    STA file_lo
    LDA image_table+1,X
    STA file_hi
    LDA #$06
    LDX file_lo
    LDY file_hi
    JSR SETNAM
    JSR load_koala
    RTS
L7caa:    ; $7caa
    RTS

show_picture:    ; $7cab
    SEI
    LDA #$00
    STA VIC_IMR
    JSR loading
    JSR choose_koala
    LDA #$7f
    STA CIA1_ICR
    STA CIA2_ICR
    LDA CIA1_ICR
    LDA CIA2_ICR
    LDX #<raster_irq
    LDY #>raster_irq
    LDA #$00
    JSR set_raster
    LDA #$1b
    STA VIC_CTRL1
    CLI
    RTS

cmd_image:    ; $7cd5
    SEI
    JSR bitmap_mode
    JSR wait_space
    CLI
    RTS

sub_7cde:    ; $7cde
    JSR bitmap_mode
    JSR wait_space
    RTS

; Nomi dei file come memorizzati. 02.KLA non è usato dalla tabella.
file_00_kla:    ; $7ce5
    !pet "00.kla"
    !byte $00
file_01_kla:    ; $7cec
    !pet "01.kla"
    !byte $00
file_02_kla:    ; $7cf3
    !pet "02.kla"
    !byte $00
file_03_kla:    ; $7cfa
    !pet "03.kla"
    !byte $00
file_04_kla:    ; $7d01
    !pet "04.kla"
    !byte $00
file_05_kla:    ; $7d08
    !pet "05.kla"
    !byte $00
file_08_kla:    ; $7d0f
    !pet "08.kla"
    !byte $00
file_09_kla:    ; $7d16
    !pet "09.kla"
    !byte $00
file_04_kla_copy:    ; $7d1d
    !pet "04.kla"
    !byte $00
file_03_kla_copy:    ; $7d24
    !pet "03.kla"
    !byte $00
file_06a_kla:    ; $7d2b
    !pet "06a.kla"
    !byte $00
file_06b_kla:    ; $7d33
    !pet "06b.kla"
    !byte $00
file_07_kla:    ; $7d3b
    !pet "07.kla"
    !byte $00
file_10_kla:    ; $7d42
    !pet "10.kla"
    !byte $00
file_12_kla:    ; $7d49
    !pet "12.kla"
    !byte $00
file_11_kla:    ; $7d50
    !pet "11.kla"
    !byte $00
file_23_kla:    ; $7d57
    !pet "23.kla"
    !byte $00
file_13_kla:    ; $7d5e
    !pet "13.kla"
    !byte $00
file_14_kla:    ; $7d65
    !pet "14.kla"
    !byte $00
file_15_kla:    ; $7d6c
    !pet "15.kla"
    !byte $00
file_16_kla:    ; $7d73
    !pet "16.kla"
    !byte $00
file_18_kla:    ; $7d7a
    !pet "18.kla"
    !byte $00
file_17_kla:    ; $7d81
    !pet "17.kla"
    !byte $00
file_19_kla:    ; $7d88
    !pet "19.kla"
    !byte $00
file_20_kla:    ; $7d8f
    !pet "20.kla"
    !byte $00
file_21_kla:    ; $7d96
    !pet "21.kla"
    !byte $00
file_22_kla:    ; $7d9d
    !pet "22.kla"
    !byte $00
file_24_kla:    ; $7da4
    !pet "24.kla"
    !byte $00
file_25_kla:    ; $7dab
    !pet "25.kla"
    !byte $00
image_table:    ; $7db2
    !word file_01_kla
    !word file_01_kla
    !word file_01_kla
    !word file_01_kla
    !word file_05_kla
    !word file_08_kla
    !word file_09_kla
    !word file_04_kla_copy
    !word file_03_kla_copy
    !word file_07_kla
    !word file_10_kla
    !word file_12_kla
    !word file_11_kla
    !word file_23_kla
    !word file_13_kla
    !word file_14_kla
    !word file_15_kla
    !word file_16_kla
    !word file_18_kla
    !word file_17_kla
    !word file_19_kla
    !word file_20_kla
    !word file_21_kla
    !word file_22_kla
    !word file_24_kla
    !word file_25_kla
file_lo:    ; $7de6
    !byte $00
file_hi:    ; $7de7
    !byte $00
memory_config:    ; $7de8
    !byte $00

wait_space:    ; $7de9
    LDA #$7f
    STA CIA1_PRA
    LDA CIA1_PRB
    AND #$10
    BEQ L7df8
    JMP wait_space
L7df8:    ; $7df8
    JSR delay
    RTS

delay:    ; $7dfc
    LDX #$ff
L7dfe:    ; $7dfe
    LDY #$ff
L7e00:    ; $7e00
    DEY
    BNE L7e00
    DEX
    BNE L7dfe
    RTS
row:    ; $7e07
    !byte $0e
column:    ; $7e08
    !byte $00
line_count:    ; $7e09
    !byte $00
more_prompt:    ; $7e0a
    !byte $50,$12,$05,$13,$13,$20,$53,$50,$41,$43,$45,$20,$06,$0f,$12,$20,$0d,$0f,$12,$05,$2e,$2e,$2e,$00

screen_pointer:    ; $7e22
    SEC
    SBC #$01
    TAX
    TXA
    ASL A
    ASL A
    ASL A
    STA $09
    TXA
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    CLC
    ADC $09
    STA $09
    LDA #$00
    ADC #$00
    STA $0a
    LDA $09
    CLC
    ADC #$00
    STA $05
    LDA $0a
    ADC #$04
    STA $06
    LDA $09
    CLC
    ADC #$00
    STA $07
    LDA $0a
    ADC #$d8
    STA $08
    RTS

sub_7e58:    ; $7e58
    JSR screen_pointer
    LDA #$20
    LDY #$27
L7e5f:    ; $7e5f
    STA ($05),Y
    LDA #$0e
    STA ($07),Y
    LDA #$20
    DEY
    BPL L7e5f
    RTS

clear_text:    ; $7e6b
    LDA #$0e
L7e6d:    ; $7e6d
    CMP #$19
    BCS L7e7b
    PHA
    JSR sub_7e58
    PLA
    CLC
    ADC #$01
    BCC L7e6d
L7e7b:    ; $7e7b
    RTS

sub_7e7c:    ; $7e7c
    INC row
    INC line_count
    LDA line_count
    CMP #$0b
    BCC L7e8c
    JSR wait_next_page
L7e8c:    ; $7e8c
    LDA #$00
    STA column
    RTS

wait_next_page:    ; $7e92
    LDA row
    JSR screen_pointer
    LDA #<more_prompt
    STA $fb
    LDA #>more_prompt
    STA $fc
    LDY #$00
    LDX column
L7ea5:    ; $7ea5
    LDA ($fb),Y
    BEQ L7eb4
    STA $05,X
    LDA #$0e
    STA $07,X
    INX
    INY
    JMP L7ea5
L7eb4:    ; $7eb4
    JSR wait_space
    JSR clear_text
    LDA #$0e
    STA row
    LDA #$00
    STA column
    STA line_count
    RTS

put_char:    ; $7ec8
    PHA
    LDA row
    JSR screen_pointer
    PLA
    LDY column
    STA ($05),Y
    LDA #$0e
    STA ($07),Y
    INC column
    LDA column
    CMP #$28
    BCC L7ee6
    JSR sub_7e7c
L7ee6:    ; $7ee6
    RTS

sub_7ee7:    ; $7ee7
    LDA #$0e
    STA row
    LDA #$00
    STA column
    STA line_count
    JSR clear_text
    RTS

loading:    ; $7ef8
    JSR CLEAR_SCREEN
    JSR sub_13a4
    LDX #$0c
    LDY #$00
    CLC
    JSR PLOT
    JSR sub_7ee7
    RTS
items_headings:    ; $7f0a
    !byte 0
    !word txt_2ada
    !byte 4
    !word txt_2cd0
    !byte 5
    !word txt_2ec6
    !byte 6
    !word txt_30b7
    !byte 7
    !word txt_32be
    !byte 8
    !word txt_34fd
    !byte 9
    !word txt_381b
    !byte 10
    !word txt_5d19
    !byte 11
    !word txt_5efc
    !byte 12
    !word txt_60e9
    !byte 13
    !word txt_62d2
    !byte 23
    !word txt_64bc
    !byte 24
    !word txt_66f8
    !byte 25
    !word txt_6906
    !byte 26
    !word txt_6aea
    !byte 27
    !word txt_6cd4
    !byte 28
    !word txt_6ebd
    !byte 29
    !word txt_707e
    !byte 30
    !word txt_7230
    !byte 31
    !word txt_740e
    !byte 32
    !word txt_75f4
    !byte 33
    !word txt_77df
    !byte $ff

list_items:    ; $7f4d
    STA $06
    LDX #$00
    LDA #$00
    STA $04
    STA $05
L7f57:    ; $7f57
    CPX #$20
    BCS L7fd5
    LDA items_table,X
    STA $fb
    LDA items_table+1,X
    STA $fc
    LDY #$00
    LDA ($fb),Y
    CMP #$ff
    BEQ L7fce
    CMP #$fe
    BEQ L7fce
    CMP $06
    BNE L7fce
    LDA #$01
    STA $04
    TXA
    PHA
    LDA $05
    BNE L7fa7
    LDY #$00
    LDA $06
L7f83:    ; $7f83
    CMP items_headings,Y
    BEQ L7f94
    CMP #$ff
    BEQ L7fa7
    INY
    INY
    INY
    LDA $06
    JMP L7f83
L7f94:    ; $7f94
    INY
    LDA items_headings,Y
    STA $fd
    INY
    LDA items_headings,Y
    STA $fe
    LDA $fd
    LDY $fe
    JSR PRINT_STRING
L7fa7:    ; $7fa7
    LDA $05
    BEQ L7fb5
    LDA #$2c
    JSR CHROUT
    LDA #$20
    JSR CHROUT
L7fb5:    ; $7fb5
    PLA
    TAX
    LDA items_table+2,X
    STA $fd
    LDA items_table+3,X
    STA $fe
    TXA
    PHA
    LDA $fd
    LDY $fe
    JSR PRINT_STRING
    PLA
    TAX
    INC $05
L7fce:    ; $7fce
    INX
    INX
    INX
    INX
    JMP L7f57
L7fd5:    ; $7fd5
    LDA $04
    BEQ L7fde
    LDA #$0a
    JSR CHROUT
L7fde:    ; $7fde
    RTS

; Se la luce è già esaurita scatta la sconfitta. Poi decrementa e controlla gli eventi.
advance_turn:    ; $7fdf
    LDA won
    BNE L8054
    LDA lost
    BNE L8054
    INC turns
    LDA light
    BEQ game_over
    SEC
    SBC #$01
    STA light
    CMP #$1d
    BEQ L8007
    CMP #$13
    BEQ L8007
    CMP #$09
    BEQ L8007
    CMP #$03
    BNE check_events
L8007:    ; $8007
    LDA #<txt_2653                  ; The lighthouse light is getting dimmer.
    LDY #>txt_2653
    JSR print_message
    JMP check_events

game_over:    ; $8011
    LDA #$01
    STA lost
    LDA #$22
    STA current_room
    JSR show_picture
    JSR describe_room
    JMP L8054

check_events:    ; $8024
    LDA turns
    CMP #$14
    BEQ L8036
    CMP #$28
    BEQ L8040
    CMP #$3c
    BEQ L804a
    JMP L8054
L8036:    ; $8036
    LDA #<txt_26c0                  ; Somewhere on the island, a bell tolls once - though no one pulls the rope.
    LDY #>txt_26c0
    JSR print_message
    JMP L8054
L8040:    ; $8040
    LDA #<txt_270d                  ; A cold wind circles you. For a moment, you hear voices under the waves.
    LDY #>txt_270d
    JSR print_message
    JMP L8054
L804a:    ; $804a
    LDA #<txt_2756                  ; The darkness thickens. The lighthouse light feels thin as paper.
    LDY #>txt_2756
    JSR print_message
    JMP L8054
L8054:    ; $8054
    RTS

; Stato iniziale della partita e variabili di lavoro.
unused_flag:    ; $8055
    !byte $00
locked:    ; $8056
    !byte $01
door_open:    ; $8057
    !byte $00
current_room:    ; $8058
    !byte $09
pier_seen:    ; $8059
    !byte $00
key_pos:    ; $805a
    !byte $00
lamp_pos:    ; $805b
    !byte $06
unused_5c:    ; $805c
    !byte $07
unused_5d:    ; $805d
    !byte $07
unused_5e:    ; $805e
    !byte $07
handle_pos:    ; $805f
    !byte $1f
medallion_pos:    ; $8060
    !byte $fe
hammer_pos:    ; $8061
    !byte $fe
crystal_pos:    ; $8062
    !byte $fe
log_pos:    ; $8063
    !byte $06
oil_pos:    ; $8064
    !byte $fe
oil_used:    ; $8065
    !byte $00
bucket_raised:    ; $8066
    !byte $00
altar_open:    ; $8067
    !byte $00
rock_broken:    ; $8068
    !byte $00
beam_aimed:    ; $8069
    !byte $00
bell_rung:    ; $806a
    !byte $00
won:    ; $806b
    !byte $00
lost:    ; $806c
    !byte $00
turns:    ; $806d
    !byte $00
light:    ; $806e
    !byte $1e
old_color:    ; $806f
    !byte $00
title_lo:    ; $8070
    !byte $00
title_hi:    ; $8071
    !byte $00
cursor_row:    ; $8072
    !byte $00
cursor_column:    ; $8073
    !byte $00
exits_column:    ; $8074
    !byte $28

; 143 coppie di puntatori a testo e gestore. La coppia finale chiude la ricerca.
command_table:    ; $8075
    !word word_image, cmd_image     ; IMAGE
    !word word_look, cmd_look       ; LOOK
    !word word_inventory, cmd_inventory; INVENTORY
    !word word_take_key, cmd_take_key; TAKE KEY
    !word word_drop_key, cmd_drop_key; DROP KEY
    !word word_take_lamp, cmd_take_lamp; TAKE LAMP
    !word word_drop_lamp, cmd_drop_lamp; DROP LAMP
    !word word_examine_key, cmd_examine_key; EXAMINE KEY
    !word word_examine_lamp, cmd_examine_lamp; EXAMINE LAMP
    !word word_examine_medallion, cmd_examine_medallion; EXAMINE MEDALLION
    !word word_examine_hammer, cmd_examine_hammer; EXAMINE HAMMER
    !word word_examine_crystal, cmd_examine_crystal; EXAMINE CRYSTAL
    !word word_examine_log, cmd_examine_log; EXAMINE LOG
    !word word_examine_oil, cmd_examine_oil; EXAMINE OIL
    !word word_take_handle, cmd_take_handle; TAKE HANDLE
    !word word_drop_handle, cmd_drop_handle; DROP HANDLE
    !word word_use_handle, cmd_use_handle; USE HANDLE
    !word word_take_medallion, cmd_take_medallion; TAKE MEDALLION
    !word word_drop_medallion, cmd_drop_medallion; DROP MEDALLION
    !word word_use_medallion, cmd_use_medallion; USE MEDALLION
    !word word_take_hammer, cmd_take_hammer; TAKE HAMMER
    !word word_drop_hammer, cmd_drop_hammer; DROP HAMMER
    !word word_use_hammer, cmd_use_hammer; USE HAMMER
    !word word_take_crystal, cmd_take_crystal; TAKE CRYSTAL
    !word word_drop_crystal, cmd_drop_crystal; DROP CRYSTAL
    !word word_use_crystal, cmd_use_crystal; USE CRYSTAL
    !word word_take_log, cmd_take_log; TAKE LOG
    !word word_drop_log, cmd_drop_log; DROP LOG
    !word word_read_log, cmd_read_log; READ LOG
    !word word_take_oil, cmd_take_oil; TAKE OIL
    !word word_drop_oil, cmd_drop_oil; DROP OIL
    !word word_use_oil, cmd_use_oil ; USE OIL
    !word word_examine_light, cmd_examine_light; EXAMINE LIGHT
    !word word_play_again, cmd_play_again; PLAY AGAIN
    !word word_exit, cmd_exit       ; EXIT
    !word word_unlock_door, cmd_unlock_door; UNLOCK DOOR
    !word word_open_door, cmd_open_door; OPEN DOOR
    !word word_go_door, cmd_go_door ; GO DOOR
    !word word_go_doorway, cmd_go_doorway; GO DOORWAY
    !word word_go_cave, cmd_go_cave ; GO CAVE
    !word word_go_passage, cmd_go_passage; GO PASSAGE
    !word word_go_beach, cmd_go_beach; GO BEACH
    !word word_go_cottage, cmd_go_cottage; GO COTTAGE
    !word word_go_bedroom, cmd_go_bedroom; GO BEDROOM
    !word word_go_church, cmd_go_church; GO CHURCH
    !word word_go_lighthouse, cmd_go_lighthouse; GO LIGHTHOUSE
    !word word_go_tower, cmd_go_tower; GO TOWER
    !word word_go_well, cmd_go_well ; GO WELL
    !word word_go_rope, cmd_go_rope ; GO ROPE
    !word word_pull_rope, bell_action; PULL ROPE
    !word word_n, cmd_n             ; N
    !word word_e, cmd_e             ; E
    !word word_s, cmd_s             ; S
    !word word_w, cmd_w             ; W
    !word word_u, cmd_u             ; U
    !word word_d, cmd_d             ; D
    !word word_examine_waves, cmd_examine_waves; EXAMINE WAVES
    !word word_examine_pier, cmd_examine_pier; EXAMINE PIER
    !word word_examine_boat, cmd_examine_boat; EXAMINE BOAT
    !word word_examine_sea, cmd_examine_sea; EXAMINE SEA
    !word word_examine_water, cmd_examine_water; EXAMINE WATER
    !word word_examine_seagulls, cmd_examine_seagulls; EXAMINE SEAGULLS
    !word word_examine_lighthouse, cmd_examine_lighthouse; EXAMINE LIGHTHOUSE
    !word word_take_waves, cannot_take_scenery; TAKE WAVES
    !word word_take_pier, cannot_take_scenery; TAKE PIER
    !word word_take_boat, cannot_take_scenery; TAKE BOAT
    !word word_take_sea, cannot_take_scenery; TAKE SEA
    !word word_take_water, cannot_take_scenery; TAKE WATER
    !word word_take_seagulls, cannot_take_scenery; TAKE SEAGULLS
    !word word_take_lighthouse, cannot_take_scenery; TAKE LIGHTHOUSE
    !word word_drop_waves, cannot_take_scenery; DROP WAVES
    !word word_drop_pier, cannot_take_scenery; DROP PIER
    !word word_drop_boat, cannot_take_scenery; DROP BOAT
    !word word_drop_sea, cannot_take_scenery; DROP SEA
    !word word_drop_water, cannot_take_scenery; DROP WATER
    !word word_drop_seagulls, cannot_take_scenery; DROP SEAGULLS
    !word word_drop_lighthouse, cannot_take_scenery; DROP LIGHTHOUSE
    !word word_examine_rocks, cmd_examine_rocks; EXAMINE ROCKS
    !word word_examine_steps, cmd_examine_steps; EXAMINE STEPS
    !word word_examine_door, cmd_examine_door; EXAMINE DOOR
    !word word_examine_handle, cmd_examine_handle; EXAMINE HANDLE
    !word word_examine_keyhole, cmd_examine_keyhole; EXAMINE KEYHOLE
    !word word_examine_staircase, cmd_examine_staircase; EXAMINE STAIRCASE
    !word word_examine_window, cmd_examine_window; EXAMINE WINDOW
    !word word_examine_bed, cmd_examine_bed; EXAMINE BED
    !word word_examine_chair, cmd_examine_chair; EXAMINE CHAIR
    !word word_examine_table, cmd_examine_table; EXAMINE TABLE
    !word word_examine_stove, cmd_examine_stove; EXAMINE STOVE
    !word word_examine_railing, cmd_examine_railing; EXAMINE RAILING
    !word word_examine_view, cmd_examine_view; EXAMINE VIEW
    !word word_examine_sand, cmd_examine_sand; EXAMINE SAND
    !word word_examine_cave, cmd_examine_cave; EXAMINE CAVE
    !word word_examine_path, cmd_examine_path; EXAMINE PATH
    !word word_examine_church, cmd_examine_church; EXAMINE CHURCH
    !word word_examine_cliffs, cmd_examine_cliffs; EXAMINE CLIFFS
    !word word_examine_opening, cmd_examine_opening; EXAMINE OPENING
    !word word_examine_walls, cmd_examine_walls; EXAMINE WALLS
    !word word_examine_bell, bell_action; EXAMINE BELL
    !word word_ring_bell, bell_action; RING BELL
    !word word_examine_markings, cmd_examine_markings; EXAMINE MARKINGS
    !word word_examine_passage, cmd_examine_passage; EXAMINE PASSAGE
    !word word_examine_floor, cmd_examine_floor; EXAMINE FLOOR
    !word word_examine_moss, cmd_examine_moss; EXAMINE MOSS
    !word word_examine_stalactites, cmd_examine_stalactites; EXAMINE STALACTITES
    !word word_examine_pews, cmd_examine_pews; EXAMINE PEWS
    !word word_examine_altar, cmd_examine_altar; EXAMINE ALTAR
    !word word_examine_glass, cmd_examine_glass; EXAMINE GLASS
    !word word_examine_trees, cmd_examine_trees; EXAMINE TREES
    !word word_examine_cottage, cmd_examine_cottage; EXAMINE COTTAGE
    !word word_examine_roof, cmd_examine_roof; EXAMINE ROOF
    !word word_examine_cliff, cmd_examine_cliff; EXAMINE CLIFF
    !word word_examine_rope, cmd_examine_rope; EXAMINE ROPE
    !word word_examine_stake, cmd_examine_stake; EXAMINE STAKE
    !word word_examine_well, cmd_examine_well; EXAMINE WELL
    !word word_examine_bucket, cmd_examine_bucket; EXAMINE BUCKET
    !word word_examine_curb, cmd_examine_curb; EXAMINE CURB
    !word word_examine_fireplace, cmd_examine_fireplace; EXAMINE FIREPLACE
    !word word_examine_wardrobe, cmd_examine_wardrobe; EXAMINE WARDROBE
    !word word_examine_mirror, cmd_examine_mirror; EXAMINE MIRROR
    !word word_examine_shore, cmd_examine_shore; EXAMINE SHORE
    !word word_examine_foam, cmd_examine_foam; EXAMINE FOAM
    !word word_examine_meadow, cmd_examine_meadow; EXAMINE MEADOW
    !word word_examine_seaweed, cmd_examine_seaweed; EXAMINE SEAWEED
    !word word_examine_wind, cmd_examine_wind; EXAMINE WIND
    !word word_examine_tower, cmd_examine_tower; EXAMINE TOWER
    !word word_examine_platform, cmd_examine_platform; EXAMINE PLATFORM
    !word word_examine_air, cmd_examine_air; EXAMINE AIR
    !word word_examine_dust, cmd_examine_dust; EXAMINE DUST
    !word word_examine_ceiling, cmd_examine_ceiling; EXAMINE CEILING
    !word word_examine_sky, cmd_examine_sky; EXAMINE SKY
    !word word_examine_stone, cmd_examine_stone; EXAMINE STONE
    !word word_examine_woods, cmd_examine_woods; EXAMINE WOODS
    !word word_examine_pools, cmd_examine_pools; EXAMINE POOLS
    !word word_examine_hook, cmd_examine_hook; EXAMINE HOOK
    !word word_examine_darkness, cmd_examine_darkness; EXAMINE DARKNESS
    !word word_examine_blanket, cmd_examine_blanket; EXAMINE BLANKET
    !word word_examine_washstand, cmd_examine_washstand; EXAMINE WASHSTAND
    !word word_examine_aisle, cmd_examine_aisle; EXAMINE AISLE
    !word word_examine_doorway, cmd_examine_doorway; EXAMINE DOORWAY
    !word word_examine_island, cmd_examine_island; EXAMINE ISLAND
    !word word_examine_mist, cmd_examine_mist; EXAMINE MIST
    !word word_examine_pilings, cmd_examine_pilings; EXAMINE PILINGS
    !word word_examine_windows, cmd_examine_windows; EXAMINE WINDOWS
    !byte $00,$00,$fe,$12
    LDA current_room
    CMP $fb
    BEQ L82c4
    LDA $02
    LDY $03
    JSR print_message
    RTS
L82c4:    ; $82c4
    LDA $fc
    STA current_room
    JSR show_picture
    JSR describe_room
    RTS
inventory_table:    ; $82d0
    !word key_pos, txt_290f
    !word lamp_pos, txt_2917
    !word handle_pos, txt_2920
    !word medallion_pos, txt_292b
    !word hammer_pos, txt_2939
    !word crystal_pos, txt_2944
    !word log_pos, txt_2950
    !word oil_pos, txt_2958
items_table:    ; $82f0
    !word key_pos, txt_2799
    !word lamp_pos, txt_279d
    !word handle_pos, txt_27a2
    !word medallion_pos, txt_27a9
    !word hammer_pos, txt_27b3
    !word crystal_pos, txt_27ba
    !word log_pos, txt_27c2
    !word oil_pos, txt_27c6

; Puntatori alle descrizioni. Alcuni numeri di stanza sono inutilizzati.
room_table:    ; $8310
    !word room_00_lighthouse_steps  ; stanza 0
    !word L12fb                     ; stanza 1
    !word L12fb                     ; stanza 2
    !word L12fb                     ; stanza 3
    !word room_04_lighthouse_outside_door; stanza 4
    !word room_05_lighthouse_ground_floor; stanza 5
    !word room_06_lighthouse_bedroom; stanza 6
    !word room_07_lighthouse_living_room; stanza 7
    !word room_08_lighthouse_top    ; stanza 8
    !word room_09_the_pier          ; stanza 9
    !word room_10_empty_beach       ; stanza 10
    !word room_11_grassy_land       ; stanza 11
    !word room_12_caves_entrance    ; stanza 12
    !word room_13_old_church        ; stanza 13
    !word L12fb                     ; stanza 14
    !word L12fb                     ; stanza 15
    !word L12fb                     ; stanza 16
    !word L12fb                     ; stanza 17
    !word L12fb                     ; stanza 18
    !word L12fb                     ; stanza 19
    !word L12fb                     ; stanza 20
    !word L12fb                     ; stanza 21
    !word L12fb                     ; stanza 22
    !word room_23_secret_cave       ; stanza 23
    !word room_24_inside_cave       ; stanza 24
    !word room_25_inside_church     ; stanza 25
    !word room_26_woods             ; stanza 26
    !word room_27_old_cottage       ; stanza 27
    !word room_28_cliff_edge        ; stanza 28
    !word room_29_rocks_below       ; stanza 29
    !word room_30_the_well          ; stanza 30
    !word room_31_living_room       ; stanza 31
    !word room_32_bedroom           ; stanza 32
    !word room_33_church_tower      ; stanza 33
    !word room_34_the_light_is_gone ; stanza 34

; Quattro byte per uscita. Origine, direzione PETSCII, destinazione e zero.
exits:    ; $8356
    !byte 0, $d3, 9, 0              ; 0 S -> 9
    !byte 0, $d7, 10, 0             ; 0 W -> 10
    !byte 0, $c5, 11, 0             ; 0 E -> 11
    !byte 0, $d5, 4, 0              ; 0 U -> 4
    !byte 4, $c4, 0, 0              ; 4 D -> 0
    !byte 5, $d5, 6, 0              ; 5 U -> 6
    !byte 6, $c4, 5, 0              ; 6 D -> 5
    !byte 6, $d5, 7, 0              ; 6 U -> 7
    !byte 7, $c4, 6, 0              ; 7 D -> 6
    !byte 7, $d5, 8, 0              ; 7 U -> 8
    !byte 8, $c4, 7, 0              ; 8 D -> 7
    !byte 9, $ce, 0, 0              ; 9 N -> 0
    !byte 10, $c5, 0, 0             ; 10 E -> 0
    !byte 10, $d7, 12, 0            ; 10 W -> 12
    !byte 11, $d7, 0, 0             ; 11 W -> 0
    !byte 11, $c5, 13, 0            ; 11 E -> 13
    !byte 12, $c5, 10, 0            ; 12 E -> 10
    !byte 12, $d7, 24, 0            ; 12 W -> 24
    !byte 13, $d7, 11, 0            ; 13 W -> 11
    !byte 13, $ce, 26, 0            ; 13 N -> 26
    !byte 13, $d3, 30, 0            ; 13 S -> 30
    !byte 13, $c5, 25, 0            ; 13 E -> 25
    !byte 30, $ce, 13, 0            ; 30 N -> 13
    !byte 26, $d3, 13, 0            ; 26 S -> 13
    !byte 26, $ce, 27, 0            ; 26 N -> 27
    !byte 27, $d3, 26, 0            ; 27 S -> 26
    !byte 27, $c5, 28, 0            ; 27 E -> 28
    !byte 27, $ce, 31, 0            ; 27 N -> 31
    !byte 31, $d3, 27, 0            ; 31 S -> 27
    !byte 31, $c5, 32, 0            ; 31 E -> 32
    !byte 32, $d7, 31, 0            ; 32 W -> 31
    !byte 28, $d7, 27, 0            ; 28 W -> 27
    !byte 28, $c4, 29, 0            ; 28 D -> 29
    !byte 29, $d5, 28, 0            ; 29 U -> 28
    !byte 25, $d5, 33, 0            ; 25 U -> 33
    !byte 25, $d7, 13, 0            ; 25 W -> 13
    !byte 24, $c5, 12, 0            ; 24 E -> 12
    !byte 33, $c4, 25, 0            ; 33 D -> 25
    !byte $ff,$00,$00,$00
    !fill 1038, 0

; Testo iniziale a righe fisse.
game_title:    ; $8800
    !byte $12
    !pet "The Lighthouse"
    !byte $92,$0d,$00
txt_8812:    ; $8812
    !pet "Its your first night as a lighthouse    "
    !byte $00
txt_883b:    ; $883b
    !pet "keeper.The last keeper is about to leave"
    !byte $00
txt_8864:    ; $8864
    !pet "for the last time, he can take no more. "
    !byte $00
txt_888d:    ; $888d
    !pet "You need to find out why,and bring peace"
    !byte $00
txt_88b6:    ; $88b6
    !pet "to the land. At all costs you must keep "
    !byte $00
txt_88df:    ; $88df
    !pet "the light burning.  Good luck...        "
    !byte $00
txt_8908:    ; $8908
    !pet "        Press SPACE to begin.           "
    !byte $00

; Carica la copertina 00.KLA.
show_cover:    ; $8931
    SEI
    LDA #$00
    STA VIC_IMR
    JSR loading
    LDA #$06
    LDX #<file_00_kla               ; 00.kla
    LDY #>file_00_kla
    JSR SETNAM
    JSR load_koala
    LDA #$7f
    STA CIA1_ICR
    STA CIA2_ICR
    LDA CIA1_ICR
    LDA CIA2_ICR
    LDX #<raster_irq
    LDY #>raster_irq
    LDA #$00
    JSR set_raster
    LDA #$1b
    STA VIC_CTRL1
    CLI
    RTS

wait_begin:    ; $8964
    JSR sub_897a
L8967:    ; $8967
    LDA #$7f
    STA CIA1_PRA
    LDA CIA1_PRB
    AND #$10
    BNE L8967
    JSR delay
    JSR sub_897a
    RTS

sub_897a:    ; $897a
    LDA #$7f
    STA CIA1_PRA
    LDA CIA1_PRB
    AND #$10
    BEQ sub_897a
    RTS

prologue:    ; $8987
    JSR status_color
    JSR clear_status
    LDX #$0d
    LDY #$00
    CLC
    JSR PLOT
    LDA #<game_title                ; The Lighthouse
    LDY #>game_title
    STA title_lo
    STY title_hi
    JSR PRINT_STRING
    JSR restore_color
    LDX #$0e
    LDY #$00
    CLC
    JSR PLOT
    LDA #<txt_8812                  ; Its your first night as a lighthouse
    LDY #>txt_8812
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_883b                  ; keeper.The last keeper is about to leave
    LDY #>txt_883b
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_8864                  ; for the last time, he can take no more.
    LDY #>txt_8864
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_888d                  ; You need to find out why,and bring peace
    LDY #>txt_888d
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_88b6                  ; to the land. At all costs you must keep
    LDY #>txt_88b6
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_88df                  ; the light burning. Good luck...
    LDY #>txt_88df
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    LDA #<txt_8908                  ; Press SPACE to begin.
    LDY #>txt_8908
    JSR PRINT_STRING
    LDA #$0a
    JSR CHROUT
    RTS
